"""
PersonaRAG - Latency and Cost Evaluation.

Three phases:
1. Aggregate existing timing data from all prior evaluation reports
   (offline, no API calls).
2. Fresh end-to-end stage-level timing of the production pipeline on the
   benchmark dataset (read-only retrieval, Gemini generation with token
   capture via usage_metadata):
     query_understanding -> query_rewrite -> dense -> sparse -> rrf_merge
     -> metadata_filter -> rerank -> context_build -> generation
   Cold-start model loads are timed separately from warm per-case stages.
3. Cost estimation from captured token counts using published Gemini
   pricing (USD per 1M tokens), with per-query and scaled projections.

Safety: read-only retrieval (VectorRepository.__new__ +
ReadOnlyChunkRepository), no MongoDB conversation writes (services called
directly, never GenerationService.generate_answer), no index creation,
only reports/latency_costs/ files are written.

Fallback: primary model gemini-3.8-flash (free-tier quota exhausted)
falls back to gemini-3.5-flash-lite with a short-retry client.
"""

from __future__ import annotations

import csv
import glob
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from bson import ObjectId
from qdrant_client import QdrantClient

from ai_evaluation.benchmark_loader import load_from_jsonl

from ai_engine.embeddings.embedding_model import EmbeddingModel
from ai_engine.retrieval.query_understanding import QueryUnderstanding
from ai_engine.retrieval.query_rewriting import QueryRewriter
from ai_engine.retrieval.dense_retrieval import DenseRetrievalService
from ai_engine.retrieval.sparse_retrieval import SparseRetrievalService
from ai_engine.retrieval.hybrid_retrieval import HybridRetrievalService
from ai_engine.retrieval.metadata_filtering import MetadataFilteringService
from ai_engine.retrieval.cross_encoder_reranking import CrossEncoderRerankingService
from ai_engine.retrieval.context_construction import ContextConstructionService
from ai_engine.generation.prompt_templates import PromptTemplates

from backend.app.core.config import settings
from backend.app.core.database import get_database, close_database_connection
from backend.app.repositories.vector_repository import VectorRepository


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_PATH = PROJECT_ROOT / "data" / "benchmarks.jsonl"
REPORTS_DIR = PROJECT_ROOT / "reports"
OUTPUT_DIR = PROJECT_ROOT / "reports" / "latency_costs"

FALLBACK_MODEL = "gemini-3.5-flash-lite"
CALL_SLEEP_SECONDS = 0.5
TOP_K = 5
MAX_CONTEXT_TOKENS = 3000

# USD per 1M tokens (Google AI Studio pricing page, Dec 2026).
# gemini-3.8-flash promotional rate valid through 2026-12-31.
PRICING_USD_PER_1M: Dict[str, Dict[str, float]] = {
    "gemini-3.8-flash": {"input": 0.75, "output": 3.75},
    "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50},
}
PRICING_SOURCE = "https://aistudio.google.com/docs/pricing (retrieved 2026-12-27)"

STAGE_KEYS = [
    "query_understanding_ms",
    "query_rewrite_ms",
    "dense_ms",
    "sparse_ms",
    "rrf_merge_ms",
    "metadata_filter_ms",
    "rerank_ms",
    "context_build_ms",
]


# ---------------------------------------------------------------------------
# Unit validation helpers
# ---------------------------------------------------------------------------

def percentile(values: List[float], pct: float) -> Optional[float]:
    """Nearest-rank percentile (pct in 0..100)."""
    if not values:
        return None
    if not 0 <= pct <= 100:
        raise ValueError("pct must be in [0, 100]")
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round(pct / 100.0 * (len(ordered) - 1)))))
    return ordered[idx]


def summarize(values: List[float]) -> Dict[str, Optional[float]]:
    """min/mean/p50/p95/max summary of a numeric list."""
    clean = [v for v in values if v is not None]
    if not clean:
        return {"n": 0, "min": None, "mean": None, "p50": None,
                "p95": None, "max": None}
    return {
        "n": len(clean),
        "min": round(min(clean), 3),
        "mean": round(statistics.mean(clean), 3),
        "p50": round(percentile(clean, 50), 3),
        "p95": round(percentile(clean, 95), 3),
        "max": round(max(clean), 3),
    }


def estimate_cost_usd(model: str, prompt_tokens: int,
                      completion_tokens: int) -> Optional[float]:
    """Cost in USD for a single call using the pricing table."""
    pricing = PRICING_USD_PER_1M.get(model)
    if pricing is None:
        return None
    return round(
        (prompt_tokens * pricing["input"]
         + completion_tokens * pricing["output"]) / 1_000_000,
        8,
    )


def validate_with_manual_examples() -> List[Dict[str, Any]]:
    tests = []

    p50 = percentile([1, 2, 3, 4, 5], 50)
    tests.append({"name": "percentile: median of 1..5",
                  "expected": 3, "actual": p50, "pass": p50 == 3})

    p95 = percentile(list(range(1, 101)), 95)
    tests.append({"name": "percentile: p95 of 1..100",
                  "expected": 95, "actual": p95, "pass": p95 == 95})

    s = summarize([10.0, 20.0, 30.0])
    tests.append({"name": "summarize: mean of 10/20/30",
                  "expected": 20.0, "actual": s["mean"],
                  "pass": s["mean"] == 20.0})

    cost = estimate_cost_usd("gemini-3.5-flash-lite", 1_000_000, 1_000_000)
    tests.append({"name": "cost: 1M in + 1M out flash-lite = 0.30+2.50",
                  "expected": 2.8, "actual": cost, "pass": cost == 2.8})

    cost2 = estimate_cost_usd("gemini-3.8-flash", 2000, 500)
    expected2 = round((2000 * 0.75 + 500 * 3.75) / 1_000_000, 8)
    tests.append({"name": "cost: 2000in+500out 3.8-flash",
                  "expected": expected2, "actual": cost2,
                  "pass": cost2 == expected2})

    cost3 = estimate_cost_usd("unknown-model", 100, 100)
    tests.append({"name": "cost: unknown model returns None",
                  "expected": None, "actual": cost3, "pass": cost3 is None})

    return tests


# ---------------------------------------------------------------------------
# Phase 1: aggregate existing timing from prior reports
# ---------------------------------------------------------------------------

TIMING_SCAN_FIELDS = (
    "execution_time_seconds",
    "generation_ms",
    "avg_generation_ms",
    "avg_query_encode_ms",
    "load_time_seconds",
    "corpus_encode_time_seconds",
)


def _scan_timing(obj: Any, found: Dict[str, List[float]]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in TIMING_SCAN_FIELDS and isinstance(value, (int, float)):
                found.setdefault(key, []).append(float(value))
            else:
                _scan_timing(value, found)
    elif isinstance(obj, list):
        for item in obj:
            _scan_timing(item, found)


def aggregate_existing_timing() -> Dict[str, Any]:
    """Offline scan of all valid JSON reports for timing fields."""
    per_report: Dict[str, Any] = {}
    for path in sorted(glob.glob(str(REPORTS_DIR / "**" / "*.json"),
                                 recursive=True)):
        rel = str(Path(path).relative_to(PROJECT_ROOT))
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            per_report[rel] = {"valid": False}
            continue
        found: Dict[str, List[float]] = {}
        _scan_timing(data, found)
        per_report[rel] = {
            "valid": True,
            "timing_fields": {
                k: summarize(v) for k, v in sorted(found.items())
            },
        }
    return per_report


# ---------------------------------------------------------------------------
# Read-only repository (no index creation)
# ---------------------------------------------------------------------------

class ReadOnlyChunkRepository:
    """Read-only MongoDB adapter without creating indexes."""

    def __init__(self):
        self.collection = get_database()["chunks"]

    @staticmethod
    def _serialize_chunk(chunk):
        chunk = dict(chunk)
        if "_id" in chunk:
            chunk["id"] = str(chunk.pop("_id"))
        if chunk.get("document_id") is not None:
            chunk["document_id"] = str(chunk["document_id"])
        return chunk

    def get_chunks_by_tenant(self, tenant_id, document_id=None):
        query = {"tenant_id": tenant_id.strip()}
        if document_id is not None:
            query["document_id"] = ObjectId(str(document_id))
        cursor = self.collection.find(query).sort(
            [("document_id", 1), ("chunk_index", 1)]
        )
        return [self._serialize_chunk(chunk) for chunk in cursor]


# ---------------------------------------------------------------------------
# Generation with token capture
# ---------------------------------------------------------------------------

def _build_limited_client(api_key: str):
    """Gemini client with short retry backoff (avoids multi-minute hangs)."""
    from google import genai
    from google.genai import types as genai_types
    try:
        return genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(
                retry_options=genai_types.HttpRetryOptions(
                    attempts=2, initial_delay=1.0, max_delay=5.0,
                )
            ),
        )
    except Exception:
        return genai.Client(api_key=api_key)


def generate_with_usage(client, model: str, prompt: str,
                        system_instruction: str, temperature: float,
                        max_output_tokens: int = 2048):
    """Single Gemini call returning (text, prompt_tokens, completion_tokens)."""
    from google.genai import types as genai_types

    config = genai_types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=config,
    )
    text = (response.text or "").strip()
    if not text:
        raise RuntimeError("Gemini returned an empty response.")
    usage = response.usage_metadata
    prompt_tokens = int(getattr(usage, "prompt_token_count", None) or 0)
    completion_tokens = int(getattr(usage, "candidates_token_count", None) or 0)
    return text, prompt_tokens, completion_tokens


def generate_primary_or_fallback(primary_client, primary_model: str,
                                 fallback_client, fallback_model: str,
                                 prompt: str, system_instruction: str,
                                 temperature: float):
    """Try primary model; on failure use fallback. Returns
    (text, model_used, prompt_tokens, completion_tokens)."""
    try:
        text, pt, ct = generate_with_usage(
            primary_client, primary_model, prompt,
            system_instruction, temperature,
        )
        return text, primary_model, pt, ct
    except Exception as primary_error:
        if fallback_client is None:
            raise
        try:
            text, pt, ct = generate_with_usage(
                fallback_client, fallback_model, prompt,
                system_instruction, temperature,
            )
            return text, fallback_model, pt, ct
        except Exception:
            raise primary_error


# ---------------------------------------------------------------------------
# Phase 2: stage-level timing
# ---------------------------------------------------------------------------

def build_services(qdrant_client) -> Dict[str, Any]:
    """Construct production services (timed cold-start separately)."""
    t0 = time.perf_counter()
    embedding_model = EmbeddingModel()
    embedding_load_ms = (time.perf_counter() - t0) * 1000

    vector_repository = VectorRepository.__new__(VectorRepository)
    vector_repository.collection_name = settings.QDRANT_COLLECTION
    vector_repository.client = qdrant_client
    vector_repository.embedding_model = embedding_model

    chunk_repository = ReadOnlyChunkRepository()

    t1 = time.perf_counter()
    reranker = CrossEncoderRerankingService()
    reranker_load_ms = (time.perf_counter() - t1) * 1000

    return {
        "query_understanding": QueryUnderstanding(),
        "query_rewriter": QueryRewriter(),
        "dense": DenseRetrievalService(vector_repository=vector_repository),
        "sparse": SparseRetrievalService(chunk_repository=chunk_repository),
        "hybrid": HybridRetrievalService(
            dense_retrieval=DenseRetrievalService(
                vector_repository=vector_repository),
            sparse_retrieval=SparseRetrievalService(
                chunk_repository=chunk_repository),
            rrf_k=60,
        ),
        "metadata_filtering": MetadataFilteringService(),
        "reranker": reranker,
        "context_constructor": ContextConstructionService(
            max_tokens=MAX_CONTEXT_TOKENS),
        "cold_start_ms": {
            "embedding_model_load_ms": round(embedding_load_ms, 1),
            "cross_encoder_load_ms": round(reranker_load_ms, 1),
        },
    }


def time_case_stages(services: Dict[str, Any], case) -> Dict[str, Any]:
    """Run one benchmark case through the production pipeline with
    per-stage timers, then generate an answer with token capture."""
    stages: Dict[str, float] = {}
    tenant_id = case.tenant_id
    query = case.question

    t = time.perf_counter()
    analysis = services["query_understanding"].analyze(query)
    stages["query_understanding_ms"] = (time.perf_counter() - t) * 1000

    if not analysis.search_required:
        return {
            "stages": stages,
            "retrieval_total_ms": round(sum(stages.values()), 1),
            "generation_ms": None,
            "model_used": None,
            "prompt_tokens": None,
            "completion_tokens": None,
            "cost_usd": None,
            "status": "skipped_greeting",
            "error": None,
            "answer_preview": "",
        }

    t = time.perf_counter()
    rewriting = services["query_rewriter"].rewrite(
        query=query,
        language=analysis.language,
        main_topic=analysis.main_topic,
        intent=analysis.intent,
    )
    stages["query_rewrite_ms"] = (time.perf_counter() - t) * 1000
    rewritten = rewriting.rewritten_query or query

    # Mirror HybridRetrievalService.search: dense, sparse, then RRF merge.
    dense_top_k = TOP_K * 2
    sparse_top_k = TOP_K * 2

    t = time.perf_counter()
    dense_results = services["dense"].search(
        query=rewritten, tenant_id=tenant_id, top_k=dense_top_k)
    stages["dense_ms"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    sparse_results = services["sparse"].search(
        query=rewritten, tenant_id=tenant_id, top_k=sparse_top_k)
    stages["sparse_ms"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    fused = services["hybrid"].reciprocal_rank_fusion(
        dense_results=dense_results, sparse_results=sparse_results)
    stages["rrf_merge_ms"] = (time.perf_counter() - t) * 1000
    candidate_chunks = fused[:TOP_K]

    t = time.perf_counter()
    filtered_chunks = services["metadata_filtering"].filter_chunks(
        chunks=candidate_chunks, tenant_id=tenant_id)
    stages["metadata_filter_ms"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    reranked_chunks = services["reranker"].rerank(
        query=query, chunks=filtered_chunks,
        tenant_id=tenant_id, top_k=TOP_K)
    stages["rerank_ms"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    context_dict = services["context_constructor"].build_context(
        chunks=reranked_chunks, tenant_id=tenant_id,
        max_tokens=MAX_CONTEXT_TOKENS)
    stages["context_build_ms"] = (time.perf_counter() - t) * 1000

    retrieval_total_ms = round(sum(stages.values()), 1)

    context_text = context_dict.get("context") or ""
    has_context = bool(context_text.strip() and reranked_chunks)

    prompt_templates = PromptTemplates()
    system_instruction = prompt_templates.build_system_prompt()

    if not has_context:
        prompt = prompt_templates.build_insufficient_information_prompt(
            question=query,
            document_context=context_text or "No relevant documents found.",
        )
        expected_status = "insufficient_information"
    else:
        prompt = prompt_templates.build_rag_prompt(
            question=query,
            document_context=context_text,
        )
        expected_status = "completed"

    primary_client = services["primary_client"]
    fallback_client = services["fallback_client"]

    t = time.perf_counter()
    try:
        answer, model_used, prompt_tokens, completion_tokens = (
            generate_primary_or_fallback(
                primary_client, settings.GEMINI_MODEL,
                fallback_client, FALLBACK_MODEL,
                prompt, system_instruction, temperature=0.2,
            )
        )
        generation_error = None
    except Exception as exc:
        elapsed = (time.perf_counter() - t) * 1000
        stages["generation_ms"] = round(elapsed, 1)
        return {
            "stages": stages,
            "retrieval_total_ms": retrieval_total_ms,
            "generation_ms": round(elapsed, 1),
            "model_used": None,
            "prompt_tokens": None,
            "completion_tokens": None,
            "cost_usd": None,
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "answer_preview": "",
        }
    generation_ms = (time.perf_counter() - t) * 1000
    stages["generation_ms"] = round(generation_ms, 1)

    cost = estimate_cost_usd(model_used, prompt_tokens, completion_tokens)

    return {
        "stages": stages,
        "retrieval_total_ms": retrieval_total_ms,
        "generation_ms": round(generation_ms, 1),
        "e2e_ms": round(retrieval_total_ms + generation_ms, 1),
        "model_used": model_used,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "cost_usd": cost,
        "status": expected_status,
        "error": generation_error,
        "answer_preview": answer[:200],
    }


# ---------------------------------------------------------------------------
# Report helpers
# ---------------------------------------------------------------------------

def _save_csv(csv_path: Path, per_case: List[Dict[str, Any]]) -> None:
    fieldnames = (
        ["case_id", "category", "status"]
        + STAGE_KEYS
        + ["retrieval_total_ms", "generation_ms", "e2e_ms",
           "model_used", "prompt_tokens", "completion_tokens",
           "total_tokens", "cost_usd", "error"]
    )
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames,
                                extrasaction="ignore")
        writer.writeheader()
        for row in per_case:
            flat = {k: row.get(k) for k in fieldnames}
            stages = row.get("stages") or {}
            for sk in STAGE_KEYS:
                flat[sk] = stages.get(sk)
            writer.writerow(flat)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("\n========== 1. UNIT VALIDATION ==========")
    tests = validate_with_manual_examples()
    all_passed = True
    for t in tests:
        status = "PASS" if t["pass"] else "FAIL"
        if not t["pass"]:
            all_passed = False
        print(f"  [{status}] {t['name']}: expected={t['expected']}, "
              f"actual={t['actual']}")
    if not all_passed:
        raise RuntimeError("Unit validation failed. Aborting.")

    print("\n========== 2. AGGREGATE EXISTING TIMING (offline) ==========")
    existing = aggregate_existing_timing()
    valid_reports = sum(1 for v in existing.values() if v.get("valid"))
    invalid_reports = len(existing) - valid_reports
    print(f"  Scanned {len(existing)} reports: {valid_reports} valid, "
          f"{invalid_reports} invalid (skipped)")
    for rel, info in existing.items():
        if not info.get("valid"):
            print(f"    [INVALID] {rel}")
            continue
        fields = info.get("timing_fields") or {}
        if fields:
            parts = ", ".join(
                f"{k}(n={v['n']})" for k, v in fields.items())
            print(f"    {rel}: {parts}")

    print("\n========== 3. LOAD BENCHMARK ==========")
    cases, load_stats = load_from_jsonl(BENCHMARK_PATH)
    validation = load_stats.get("validation")
    if validation is not None and hasattr(validation, "is_valid") \
            and not validation.is_valid:
        raise RuntimeError("Benchmark validation failed.")
    print(f"Loaded {len(cases)} cases")

    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    primary_model = settings.GEMINI_MODEL
    print(f"Primary model: {primary_model}, fallback: {FALLBACK_MODEL}")
    for m in (primary_model, FALLBACK_MODEL):
        if m not in PRICING_USD_PER_1M:
            print(f"  WARNING: no pricing entry for {m}; "
                  f"cost will be None for that model")

    print("\n========== 4. STAGE TIMING (read-only, warm) ==========")
    qdrant_client = QdrantClient(
        url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY, timeout=30)
    if not qdrant_client.collection_exists(settings.QDRANT_COLLECTION):
        raise RuntimeError(
            f"Collection {settings.QDRANT_COLLECTION} missing.")

    primary_client = _build_limited_client(settings.GEMINI_API_KEY)
    fallback_client = _build_limited_client(settings.GEMINI_API_KEY)

    per_case: List[Dict[str, Any]] = []
    try:
        services = build_services(qdrant_client)
        cold_start = services.pop("cold_start_ms")
        services["primary_client"] = primary_client
        services["fallback_client"] = fallback_client
        print(f"  Cold start: embedding="
              f"{cold_start['embedding_model_load_ms']}ms, "
              f"cross_encoder={cold_start['cross_encoder_load_ms']}ms")
        print(f"  (cold-start loads excluded from per-case stage timings)")

        run_start = time.time()
        for idx, case in enumerate(cases, 1):
            try:
                result = time_case_stages(services, case)
            except Exception as exc:
                result = {
                    "stages": {}, "retrieval_total_ms": None,
                    "generation_ms": None, "e2e_ms": None,
                    "model_used": None, "prompt_tokens": None,
                    "completion_tokens": None, "cost_usd": None,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "answer_preview": "",
                }
            entry = {
                "case_id": case.case_id,
                "category": case.category,
                **result,
            }
            per_case.append(entry)
            stage_bits = " ".join(
                f"{k.replace('_ms', '')}={result['stages'][k]:.0f}"
                for k in STAGE_KEYS if k in result.get("stages", {}))
            print(f"  [{idx}/{len(cases)}] {case.case_id}: "
                  f"{result['status']} | {stage_bits} | "
                  f"gen={result.get('generation_ms')}ms "
                  f"tok={result.get('total_tokens')} "
                  f"cost=${result.get('cost_usd')} "
                  f"[{result.get('model_used')}]")
            time.sleep(CALL_SLEEP_SECONDS)
        wall_seconds = time.time() - run_start
    finally:
        qdrant_client.close()
        print("  Qdrant connection closed.")

    print("\n========== 5. STAGE SUMMARY & COST ==========")
    ok = [e for e in per_case if e["status"] != "error"]
    errors = [e for e in per_case if e["status"] == "error"]

    stage_summary = {}
    for sk in STAGE_KEYS + ["retrieval_total_ms", "generation_ms", "e2e_ms"]:
        vals = []
        for e in ok:
            if sk in (e.get("stages") or {}):
                vals.append(e["stages"][sk])
            elif e.get(sk) is not None:
                vals.append(e[sk])
        stage_summary[sk] = summarize(vals)

    for sk, s in stage_summary.items():
        if s["n"]:
            print(f"  {sk}: mean={s['mean']}ms p95={s['p95']}ms "
                  f"(n={s['n']})")

    total_prompt = sum(e.get("prompt_tokens") or 0 for e in ok)
    total_completion = sum(e.get("completion_tokens") or 0 for e in ok)
    total_cost = sum(e.get("cost_usd") or 0 for e in ok)
    n_gen = sum(1 for e in ok if e.get("generation_ms") is not None)

    print(f"\n  Tokens: prompt={total_prompt}, completion={total_completion}, "
          f"total={total_prompt + total_completion}")
    print(f"  Measured cost (USD): {total_cost:.6f} over {n_gen} generations")

    avg_cost = total_cost / n_gen if n_gen else None
    avg_prompt = total_prompt / n_gen if n_gen else None
    avg_completion = total_completion / n_gen if n_gen else None

    projections = {}
    if avg_cost is not None:
        for n in (1_000, 10_000, 100_000):
            projections[f"cost_usd_per_{n}_queries"] = round(avg_cost * n, 4)
        print("  Projections (avg per-query cost):")
        for k, v in projections.items():
            print(f"    {k}: ${v}")

    # Per-model breakdown
    by_model: Dict[str, Dict[str, Any]] = {}
    for e in ok:
        m = e.get("model_used")
        if not m:
            continue
        bucket = by_model.setdefault(m, {
            "count": 0, "prompt_tokens": 0, "completion_tokens": 0,
            "cost_usd": 0.0, "generation_ms": [],
        })
        bucket["count"] += 1
        bucket["prompt_tokens"] += e.get("prompt_tokens") or 0
        bucket["completion_tokens"] += e.get("completion_tokens") or 0
        bucket["cost_usd"] += e.get("cost_usd") or 0.0
        if e.get("generation_ms") is not None:
            bucket["generation_ms"].append(e["generation_ms"])
    for m, b in by_model.items():
        b["cost_usd"] = round(b["cost_usd"], 8)
        b["generation_ms"] = summarize(b["generation_ms"])
        p = PRICING_USD_PER_1M.get(m)
        b["pricing_usd_per_1m"] = p
        print(f"  Model {m}: n={b['count']}, "
              f"prompt={b['prompt_tokens']}, "
              f"completion={b['completion_tokens']}, "
              f"cost=${b['cost_usd']}, "
              f"gen_mean={b['generation_ms']['mean']}ms")

    print("\n========== 6. SAVE REPORTS ==========")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = OUTPUT_DIR / f"latency_costs_{timestamp}.json"
    csv_path = OUTPUT_DIR / f"latency_costs_{timestamp}.csv"

    report = {
        "evaluation": "Latency and Cost Evaluation",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "benchmark_path": str(BENCHMARK_PATH),
        "primary_model": primary_model,
        "fallback_model": FALLBACK_MODEL,
        "metrics": [
            "stage_latency", "retrieval_latency", "generation_latency",
            "cold_start_latency", "token_usage", "cost_usd",
            "cost_projections",
        ],
        "pricing": {
            "usd_per_1m_tokens": PRICING_USD_PER_1M,
            "source": PRICING_SOURCE,
        },
        "conversation_writes": False,
        "database_writes": False,
        "index_creates": False,
        "retrieval_read_only": True,
        "unit_validation": {"all_passed": all_passed, "tests": tests},
        "statistics": {
            "total_cases": len(cases),
            "ok_cases": len(ok),
            "error_cases": len(errors),
            "wall_time_seconds": round(wall_seconds, 1),
        },
        "phase1_existing_reports": existing,
        "phase2_stage_timing": {
            "cold_start_ms": cold_start,
            "stage_summary": stage_summary,
            "per_case": per_case,
        },
        "phase3_cost": {
            "total_prompt_tokens": total_prompt,
            "total_completion_tokens": total_completion,
            "total_tokens": total_prompt + total_completion,
            "total_cost_usd": round(total_cost, 8),
            "generations_measured": n_gen,
            "avg_prompt_tokens": round(avg_prompt, 1) if avg_prompt else None,
            "avg_completion_tokens": (round(avg_completion, 1)
                                      if avg_completion else None),
            "avg_cost_usd_per_query": (round(avg_cost, 8)
                                       if avg_cost else None),
            "projections": projections,
            "by_model": by_model,
        },
    }

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=str)
    print(f"  JSON report: {json_path}")

    _save_csv(csv_path, per_case)
    print(f"  CSV report:  {csv_path}")

    print("\nEVALUATION COMPLETED SUCCESSFULLY.")
    return report


if __name__ == "__main__":
    try:
        main()
    finally:
        close_database_connection()
