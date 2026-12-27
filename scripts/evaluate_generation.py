"""
PersonaRAG - Generation Comparison.

Compares generation configurations on the benchmark dataset with retrieval
frozen (production hybrid + cross-encoder, reranked once per case):
- temp_0.0   : temperature 0.0 (deterministic), context 3000
- temp_0.2   : temperature 0.2 (production),    context 3000
- temp_0.7   : temperature 0.7 (creative),      context 3000
- ctx_1000   : temperature 0.2,                 context 1000 (truncated)

Phase 1 freezes retrieval (read-only, reranked_chunks per question).
Phase 2 rebuilds context per arm and generates answers via GenerationService.

Safety: conversation_id=None (no MongoDB conversation writes), retrieval is
read-only (VectorRepository.__new__ + ReadOnlyChunkRepository), only reports/
files are written.

Metrics (no LLM judge): status distribution, abstention on insufficient_info,
citation precision/recall vs expected_sources, expected-answer n-gram overlap,
relevant-passage overlap, answer length, generation latency, model used.
"""

from __future__ import annotations

import csv
import json
import math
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
from ai_engine.retrieval.retrieval_pipeline import RetrievalPipeline
from ai_engine.generation.generation_service import GenerationService
from ai_engine.generation.gemini_service import GeminiService, GeminiGenerationError
from ai_engine.generation.prompt_templates import PromptTemplates

from backend.app.core.config import settings
from backend.app.core.database import get_database, close_database_connection
from backend.app.repositories.vector_repository import VectorRepository


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_PATH = PROJECT_ROOT / "data" / "benchmarks.jsonl"
OUTPUT_DIR = PROJECT_ROOT / "reports" / "generation_comparisons"

FALLBACK_MODEL = "gemini-3.5-flash-lite"
EVAL_USER_ID = "eval-user"
CALL_SLEEP_SECONDS = 0.5
CHAR_NGRAM_SIZE = 5

ARMS = [
    {"arm": "temp_0.0", "role": "deterministic",
     "temperature": 0.0, "max_context_tokens": 3000},
    {"arm": "temp_0.2", "role": "production",
     "temperature": 0.2, "max_context_tokens": 3000},
    {"arm": "temp_0.7", "role": "creative",
     "temperature": 0.7, "max_context_tokens": 3000},
    {"arm": "ctx_1000", "role": "truncated_context",
     "temperature": 0.2, "max_context_tokens": 1000},
]


# ---------------------------------------------------------------------------
# Read-only adapters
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


class FrozenRetrievalPipeline:
    """Replays frozen reranked_chunks; rebuilds context per max_context_tokens."""

    def __init__(self, frozen_reranked: Dict[str, List[dict]],
                 context_service: ContextConstructionService):
        self.frozen_reranked = frozen_reranked
        self.context_service = context_service

    def run(self, query, tenant_id, max_context_tokens=None, **kwargs):
        reranked = self.frozen_reranked.get(query, [])
        if not reranked:
            return {
                "status": "skipped",
                "tenant_id": tenant_id,
                "query": query,
                "reranked_chunks": [],
                "context": {
                    "context": "", "chunks": [], "sources": [],
                    "total_tokens": 0,
                    "max_tokens": max_context_tokens or 3000,
                },
            }

        context_dict = self.context_service.build_context(
            chunks=reranked,
            tenant_id=tenant_id,
            max_tokens=max_context_tokens,
        )
        return {
            "status": "completed",
            "tenant_id": tenant_id,
            "query": query,
            "reranked_chunks": reranked,
            "context": context_dict,
        }


class ArmGeminiService:
    """GeminiService wrapper: arm temperature + primary/fallback model."""

    def __init__(self, temperature: float, primary_model: str,
                 fallback_model: str, api_key: str):
        self.temperature = temperature
        self.model_used = None
        self.primary = GeminiService(
            api_key=api_key, model=primary_model,
            client=_build_limited_client(api_key),
        )
        self.fallback = None
        if fallback_model and fallback_model != primary_model:
            self.fallback = GeminiService(
                api_key=api_key, model=fallback_model,
                client=_build_limited_client(api_key),
            )

    def generate(self, prompt, system_instruction=None,
                 temperature=None, max_output_tokens=2048):
        temp = self.temperature if temperature is None else temperature
        try:
            result = self.primary.generate(
                prompt=prompt, system_instruction=system_instruction,
                temperature=temp, max_output_tokens=max_output_tokens,
            )
            self.model_used = self.primary.model
            return result
        except (GeminiGenerationError, Exception) as primary_error:
            if self.fallback is None:
                raise
            try:
                result = self.fallback.generate(
                    prompt=prompt, system_instruction=system_instruction,
                    temperature=temp, max_output_tokens=max_output_tokens,
                )
                self.model_used = self.fallback.model
                return result
            except Exception:
                raise primary_error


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


# ---------------------------------------------------------------------------
# Metric helpers
# ---------------------------------------------------------------------------

def _normalize_ws(text: str) -> str:
    return " ".join((text or "").split())


def _char_ngrams(text: str, n: int = CHAR_NGRAM_SIZE) -> set:
    compact = text.replace(" ", "_")
    if len(compact) < n:
        return {compact} if compact else set()
    return {compact[i : i + n] for i in range(len(compact) - n + 1)}


def ngram_recall(reference: str, candidate: str, n: int = CHAR_NGRAM_SIZE) -> float:
    """Fraction of reference n-grams present in candidate."""
    ref = _normalize_ws(reference).lower()
    cand = _normalize_ws(candidate).lower()
    if not ref or not cand:
        return 0.0
    ref_grams = _char_ngrams(ref, n)
    cand_grams = _char_ngrams(cand, n)
    if not ref_grams:
        return 0.0
    return len(ref_grams & cand_grams) / len(ref_grams)


def citation_metrics(citations: List[dict], expected_sources: List[dict]) -> Dict[str, Optional[float]]:
    """Precision/recall of citations vs expected (document_id, chunk_id)."""
    def key(doc, chunk):
        return (str(doc or ""), str(chunk or ""))

    returned = {
        key(c.get("document_id"), c.get("chunk_id"))
        for c in citations or []
        if c.get("document_id") or c.get("chunk_id")
    }
    expected = {
        key(s.get("document_id"), s.get("chunk_id"))
        for s in expected_sources or []
        if s.get("document_id") or s.get("chunk_id")
    }

    if not returned and not expected:
        return {"precision": None, "recall": None, "f1": None}
    if not returned:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    if not expected:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}

    hits = len(returned & expected)
    precision = hits / len(returned)
    recall = hits / len(expected)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {"precision": round(precision, 4),
            "recall": round(recall, 4), "f1": round(f1, 4)}


def max_passage_overlap(answer: str, passages: List[str]) -> float:
    if not passages:
        return 0.0
    return max(ngram_recall(p, answer) for p in passages)


# ---------------------------------------------------------------------------
# Unit validation
# ---------------------------------------------------------------------------

def validate_with_manual_examples() -> List[Dict[str, Any]]:
    tests = []

    ov = ngram_recall("computer systems to perform tasks",
                      "AI enables computer systems to perform tasks today")
    tests.append({"name": "ngram_recall: full containment",
                  "expected": 1.0, "actual": round(ov, 4), "pass": ov >= 0.99})

    ov2 = ngram_recall("abcdef", "zzz")
    tests.append({"name": "ngram_recall: no overlap",
                  "expected": 0.0, "actual": round(ov2, 4), "pass": ov2 == 0.0})

    cm = citation_metrics(
        [{"document_id": "d1", "chunk_id": "c1"}],
        [{"document_id": "d1", "chunk_id": "c1"}],
    )
    tests.append({"name": "citation: perfect match",
                  "expected": 1.0, "actual": cm["f1"], "pass": cm["f1"] == 1.0})

    cm2 = citation_metrics(
        [{"document_id": "d1", "chunk_id": "c1"},
         {"document_id": "d1", "chunk_id": "c2"}],
        [{"document_id": "d1", "chunk_id": "c1"}],
    )
    tests.append({"name": "citation: precision 0.5 recall 1.0",
                  "expected": [0.5, 1.0],
                  "actual": [cm2["precision"], cm2["recall"]],
                  "pass": cm2["precision"] == 0.5 and cm2["recall"] == 1.0})

    cm3 = citation_metrics([], [{"document_id": "d1", "chunk_id": "c1"}])
    tests.append({"name": "citation: empty returned",
                  "expected": 0.0, "actual": cm3["recall"],
                  "pass": cm3["recall"] == 0.0})

    mp = max_passage_overlap("Artificial intelligence enables computer systems.",
                             ["Artificial intelligence enables computer systems to perform tasks."])
    tests.append({"name": "passage overlap: partial",
                  "expected": "> 0.5", "actual": round(mp, 4), "pass": mp > 0.5})

    # FrozenRetrievalPipeline respects max_context_tokens
    frozen = FrozenRetrievalPipeline(
        frozen_reranked={"q1": [{"chunk_id": "a", "tenant_id": "t",
                                 "text": "hello world", "rerank_score": 1.0}]},
        context_service=ContextConstructionService(max_tokens=3000),
    )
    r = frozen.run(query="q1", tenant_id="t", max_context_tokens=1000)
    tests.append({"name": "FrozenPipeline returns context",
                  "expected": True,
                  "actual": bool(r.get("context", {}).get("context")),
                  "pass": bool(r.get("context", {}).get("context"))})
    tests.append({"name": "FrozenPipeline max_tokens respected",
                  "expected": 1000,
                  "actual": r["context"].get("max_tokens"),
                  "pass": r["context"].get("max_tokens") == 1000})

    return tests


# ---------------------------------------------------------------------------
# Phase 1: freeze retrieval
# ---------------------------------------------------------------------------

def freeze_retrieval(qdrant_client, evaluable_cases) -> Dict[str, List[dict]]:
    """Run production pipeline once per case; return {question: reranked_chunks}."""
    vector_repository = VectorRepository.__new__(VectorRepository)
    vector_repository.collection_name = settings.QDRANT_COLLECTION
    vector_repository.client = qdrant_client
    vector_repository.embedding_model = EmbeddingModel()

    chunk_repository = ReadOnlyChunkRepository()
    dense = DenseRetrievalService(vector_repository=vector_repository)
    sparse = SparseRetrievalService(chunk_repository=chunk_repository)
    hybrid = HybridRetrievalService(dense_retrieval=dense,
                                    sparse_retrieval=sparse, rrf_k=60)

    pipeline = RetrievalPipeline(
        query_understanding=QueryUnderstanding(),
        query_rewriter=QueryRewriter(),
        hybrid_retrieval=hybrid,
        metadata_filtering=MetadataFilteringService(),
        reranker=CrossEncoderRerankingService(),
        context_constructor=ContextConstructionService(),
    )

    frozen: Dict[str, List[dict]] = {}
    for idx, case in enumerate(evaluable_cases, 1):
        result = pipeline.run(
            query=case.question,
            tenant_id=case.tenant_id,
            top_k=5,
        )
        reranked = result.get("reranked_chunks", []) if result.get("status") != "skipped" else []
        frozen[case.question] = reranked
        print(f"  [{idx}/{len(evaluable_cases)}] {case.case_id}: "
              f"frozen {len(reranked)} chunks")
    return frozen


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
        print(f"  [{status}] {t['name']}: expected={t['expected']}, actual={t['actual']}")
    if not all_passed:
        raise RuntimeError("Unit validation failed. Aborting.")

    print("\n========== 2. LOAD BENCHMARK ==========")
    cases, load_stats = load_from_jsonl(BENCHMARK_PATH)
    validation = load_stats.get("validation")
    if validation is not None and hasattr(validation, "is_valid") and not validation.is_valid:
        raise RuntimeError("Benchmark validation failed.")
    evaluable_cases = [c for c in cases if c.category != "insufficient_info"]
    excluded_cases = [c for c in cases if c.category == "insufficient_info"]
    insufficient_cases = [c for c in cases if c.category == "insufficient_info"]
    print(f"Loaded {len(cases)} cases: {len(evaluable_cases)} evaluable, "
          f"{len(excluded_cases)} excluded from macro (retained for abstention)")

    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    print(f"Primary model: {settings.GEMINI_MODEL}, fallback: {FALLBACK_MODEL}")

    print("\n========== 3. FREEZE RETRIEVAL (read-only) ==========")
    qdrant_client = QdrantClient(
        url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY, timeout=30,
    )
    if not qdrant_client.collection_exists(settings.QDRANT_COLLECTION):
        raise RuntimeError(f"Collection {settings.QDRANT_COLLECTION} missing.")

    try:
        # Freeze for all cases (including insufficient_info for abstention test)
        all_for_freeze = evaluable_cases + insufficient_cases
        frozen = freeze_retrieval(qdrant_client, all_for_freeze)
        print(f"Frozen retrieval for {len(frozen)} questions.")
    finally:
        qdrant_client.close()
        print("Qdrant connection closed.")

    context_service = ContextConstructionService(max_tokens=3000)

    print("\n========== 4. RUN GENERATION ARMS ==========")
    arm_results: List[Dict[str, Any]] = []

    # Cases to evaluate: evaluable + insufficient (abstention)
    cases_to_run = evaluable_cases + insufficient_cases

    for arm_cfg in ARMS:
        arm_name = arm_cfg["arm"]
        print(f"\n--- ARM: {arm_name} ({arm_cfg['role']}) — "
              f"temp={arm_cfg['temperature']}, ctx={arm_cfg['max_context_tokens']} ---")

        gemini = ArmGeminiService(
            temperature=arm_cfg["temperature"],
            primary_model=settings.GEMINI_MODEL,
            fallback_model=FALLBACK_MODEL,
            api_key=settings.GEMINI_API_KEY,
        )
        frozen_pipeline = FrozenRetrievalPipeline(
            frozen_reranked=frozen, context_service=context_service,
        )
        generation_service = GenerationService(
            retrieval_pipeline=frozen_pipeline,
            gemini_service=gemini,
            prompt_templates=PromptTemplates(),
            professional_profile_service=None,
            conversation_service=None,
        )

        per_case: List[Dict[str, Any]] = []
        start = time.time()

        for idx, case in enumerate(cases_to_run, 1):
            case_start = time.time()
            try:
                result = generation_service.generate_answer(
                    question=case.question,
                    tenant_id=case.tenant_id,
                    user_id=EVAL_USER_ID,
                    conversation_id=None,
                    professional_profile=None,
                    max_context_tokens=arm_cfg["max_context_tokens"],
                    include_citations=True,
                )
            except Exception as exc:
                elapsed = (time.time() - case_start) * 1000
                per_case.append({
                    "case_id": case.case_id,
                    "category": case.category,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "generation_ms": round(elapsed, 1),
                    "model_used": gemini.model_used,
                })
                print(f"  [{idx}/{len(cases_to_run)}] {case.case_id}: "
                      f"ERROR {type(exc).__name__}: {exc}")
                time.sleep(CALL_SLEEP_SECONDS)
                continue

            elapsed = (time.time() - case_start) * 1000
            answer = result.get("answer", "")
            status = result.get("status", "unknown")
            citations = result.get("citations", [])

            # Metrics
            exp_answer = case.expected_answer or ""
            passages = case.relevant_passages or []
            expect_overlap = round(ngram_recall(exp_answer, answer), 4) if exp_answer else None
            passage_overlap = round(max_passage_overlap(answer, passages), 4) if passages else None
            cit = citation_metrics(citations, case.expected_sources or [])

            entry = {
                "case_id": case.case_id,
                "category": case.category,
                "status": status,
                "answer_length": len(answer),
                "citation_count": len(citations),
                "citation_precision": cit["precision"],
                "citation_recall": cit["recall"],
                "citation_f1": cit["f1"],
                "expectation_overlap": expect_overlap,
                "passage_overlap": passage_overlap,
                "generation_ms": round(elapsed, 1),
                "model_used": gemini.model_used,
                "error": None,
                "answer_preview": answer[:200],
            }
            per_case.append(entry)
            print(f"  [{idx}/{len(cases_to_run)}] {case.case_id}: {status}, "
                  f"cit P={cit['precision']} R={cit['recall']}, "
                  f"exp_ov={expect_overlap}, {elapsed:.0f}ms "
                  f"[{gemini.model_used}]")
            time.sleep(CALL_SLEEP_SECONDS)

        total_time = time.time() - start

        # Aggregate
        ok_cases = [e for e in per_case if e["status"] != "error"]
        completed = [e for e in ok_cases if e["status"] == "completed"]
        insufficient = [e for e in ok_cases if e["status"] == "insufficient_information"]
        errors = [e for e in per_case if e["status"] == "error"]

        factual = [e for e in completed if e["category"] != "insufficient_info"]
        abstention = [e for e in ok_cases if e["category"] == "insufficient_info"]

        def _mean(vals):
            vals = [v for v in vals if v is not None]
            return round(statistics.mean(vals), 4) if vals else None

        macro = {
            "completed_count": len(completed),
            "insufficient_count": len(insufficient),
            "error_count": len(errors),
            "citation_precision": _mean([e["citation_precision"] for e in factual]),
            "citation_recall": _mean([e["citation_recall"] for e in factual]),
            "citation_f1": _mean([e["citation_f1"] for e in factual]),
            "expectation_overlap": _mean([e["expectation_overlap"] for e in factual]),
            "passage_overlap": _mean([e["passage_overlap"] for e in factual]),
            "abstention_expectation_overlap": _mean(
                [e["expectation_overlap"] for e in abstention]),
            "avg_generation_ms": _mean([e["generation_ms"] for e in ok_cases]),
            "avg_answer_length": _mean([e["answer_length"] for e in ok_cases]),
        }

        print(f"\n  {arm_name}: {len(ok_cases)} ok, {len(errors)} errors, "
              f"{total_time:.1f}s total")
        print(f"  factual overlap={macro['expectation_overlap']}, "
              f"citation F1={macro['citation_f1']}, "
              f"abstention overlap={macro['abstention_expectation_overlap']}, "
              f"avg {macro['avg_generation_ms']}ms")

        arm_results.append({
            "arm": arm_name,
            "role": arm_cfg["role"],
            "temperature": arm_cfg["temperature"],
            "max_context_tokens": arm_cfg["max_context_tokens"],
            "macro_averages": macro,
            "per_case": per_case,
            "execution_time_seconds": round(total_time, 3),
        })

    print("\n========== 5. SELECT BEST ARM ==========")
    valid = [r for r in arm_results if r["macro_averages"].get("expectation_overlap") is not None]
    if not valid:
        raise RuntimeError("No arm produced scorable results.")

    best = max(
        valid,
        key=lambda r: (
            r["macro_averages"].get("expectation_overlap") or 0,
            r["macro_averages"].get("citation_f1") or 0,
        ),
    )
    print(f"Best arm: {best['arm']} "
          f"(expectation_overlap={best['macro_averages']['expectation_overlap']}, "
          f"citation_f1={best['macro_averages']['citation_f1']})")

    ranked = sorted(
        valid,
        key=lambda r: (
            r["macro_averages"].get("expectation_overlap") or 0,
            r["macro_averages"].get("citation_f1") or 0,
        ),
        reverse=True,
    )
    print("\n  Ranking (expectation_overlap, then citation_f1):")
    for i, r in enumerate(ranked, 1):
        m = r["macro_averages"]
        print(f"    {i}. {r['arm']} ({r['role']}): "
              f"overlap={m['expectation_overlap']}, citF1={m['citation_f1']}, "
              f"abstain_ov={m['abstention_expectation_overlap']}, "
              f"err={m['error_count']}")

    print("\n========== 6. SAVE REPORTS ==========")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = OUTPUT_DIR / f"generation_{timestamp}.json"
    csv_path = OUTPUT_DIR / f"generation_{timestamp}.csv"

    report = {
        "evaluation": "Generation Comparison",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "benchmark_path": str(BENCHMARK_PATH),
        "retrieval_frozen": True,
        "primary_model": settings.GEMINI_MODEL,
        "fallback_model": FALLBACK_MODEL,
        "arms_tested": [a["arm"] for a in ARMS],
        "metrics": [
            "status_distribution", "citation_precision_recall",
            "expectation_ngram_overlap", "passage_overlap",
            "abstention_overlap", "generation_latency",
        ],
        "conversation_writes": False,
        "database_writes": False,
        "unit_validation": {"all_passed": all_passed, "tests": tests},
        "statistics": {
            "total_cases": len(cases),
            "evaluable_cases": len(evaluable_cases),
            "excluded_insufficient_info": len(excluded_cases),
        },
        "results": arm_results,
        "best_arm": {
            "arm": best["arm"],
            "role": best["role"],
            "selection_metric": "expectation_overlap (tiebreak: citation_f1)",
            "expectation_overlap": best["macro_averages"]["expectation_overlap"],
            "citation_f1": best["macro_averages"]["citation_f1"],
            "abstention_overlap": best["macro_averages"]["abstention_expectation_overlap"],
        },
    }

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    # CSV: one row per arm
    csv_fields = [
        "arm", "role", "temperature", "max_context_tokens",
        "completed_count", "insufficient_count", "error_count",
        "citation_precision", "citation_recall", "citation_f1",
        "expectation_overlap", "passage_overlap",
        "abstention_expectation_overlap",
        "avg_generation_ms", "avg_answer_length",
        "execution_time_seconds",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for r in arm_results:
            m = r["macro_averages"]
            writer.writerow({
                "arm": r["arm"],
                "role": r["role"],
                "temperature": r["temperature"],
                "max_context_tokens": r["max_context_tokens"],
                "completed_count": m["completed_count"],
                "insufficient_count": m["insufficient_count"],
                "error_count": m["error_count"],
                "citation_precision": m["citation_precision"],
                "citation_recall": m["citation_recall"],
                "citation_f1": m["citation_f1"],
                "expectation_overlap": m["expectation_overlap"],
                "passage_overlap": m["passage_overlap"],
                "abstention_expectation_overlap": m["abstention_expectation_overlap"],
                "avg_generation_ms": m["avg_generation_ms"],
                "avg_answer_length": m["avg_answer_length"],
                "execution_time_seconds": r["execution_time_seconds"],
            })

    print(f"  JSON report: {json_path}")
    print(f"  CSV report:  {csv_path}")
    print("\nEVALUATION COMPLETED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
