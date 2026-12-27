"""
PersonaRAG - Reranking Comparison.

Compares reranking strategies on the benchmark dataset with hybrid retrieval
fixed (production config, rrf_k=60):
- none               : identity passthrough (preserves retrieval order)
- cross_encoder      : cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (production)
- cross_encoder_alt  : cross-encoder/ms-marco-MiniLM-L-6-v2 (alternative)

Evaluation points from each pipeline.run():
- filtered : pre-rerank order (reference — identical across arms)
- reranked : post-rerank order (the actual comparison)

Read-only: VectorRepository.__new__ + ReadOnlyChunkRepository —
no MongoDB or Qdrant indexes are created.

insufficient_info cases are excluded from standard macro averages.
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

from backend.app.core.config import settings
from backend.app.core.database import get_database, close_database_connection
from backend.app.repositories.vector_repository import VectorRepository


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_PATH = PROJECT_ROOT / "data" / "benchmarks.jsonl"
OUTPUT_DIR = PROJECT_ROOT / "reports" / "reranking_comparisons"

K_VALUES = [1, 3, 5, 10]
RETRIEVAL_TOP_K = max(K_VALUES)

RERANKER_ARMS = [
    {"arm": "none", "role": "baseline",
     "model_name": None},
    {"arm": "cross_encoder", "role": "production",
     "model_name": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"},
    {"arm": "cross_encoder_alt", "role": "candidate",
     "model_name": "cross-encoder/ms-marco-MiniLM-L-6-v2"},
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


class IdentityReranker:
    """No-op reranker baseline: preserves retrieval order.

    Satisfies the same contract as CrossEncoderRerankingService:
    - same rerank() signature
    - tenant/document isolation before output
    - does not mutate input dicts
    - sets rerank_score (positional, descending) for context constructor
    - truncates to top_k
    """

    def rerank(self, query, chunks, tenant_id, top_k=None, document_id=None):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("Tenant ID must be a non-empty string")
        tenant_id = tenant_id.strip()
        if not isinstance(chunks, (list, tuple)):
            raise ValueError("Chunks must be a list or tuple")
        for chunk in chunks:
            if not isinstance(chunk, dict):
                raise ValueError("Every chunk must be a dictionary")
        if top_k is not None:
            if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
                raise ValueError("top_k must be a positive integer")
        if document_id is not None:
            if not isinstance(document_id, str) or not document_id.strip():
                raise ValueError("Document ID must be a non-empty string")
            document_id = document_id.strip()

        candidates = []
        for chunk in chunks:
            if chunk.get("tenant_id") != tenant_id:
                continue
            if document_id is not None and chunk.get("document_id") != document_id:
                continue
            candidates.append(chunk)

        if not candidates:
            return []

        reranked = []
        total = len(candidates)
        for index, chunk in enumerate(candidates):
            result = dict(chunk)
            # Positional score: earlier retrieval rank → higher score.
            # Guarantees retrieval order is preserved after context
            # constructor re-sorts by rerank_score descending.
            result["rerank_score"] = float(total - index)
            reranked.append(result)

        if top_k is not None:
            reranked = reranked[:top_k]
        return reranked


# ---------------------------------------------------------------------------
# Metric helpers
# ---------------------------------------------------------------------------

def extract_chunk_ids(chunks):
    """Extract unique chunk IDs while preserving ranking order."""
    unique_ids = []
    seen = set()
    for chunk in chunks or []:
        chunk_id = chunk.get("chunk_id")
        if chunk_id is None:
            chunk_id = chunk.get("id")
        if chunk_id is None:
            continue
        chunk_id = str(chunk_id)
        if chunk_id not in seen:
            seen.add(chunk_id)
            unique_ids.append(chunk_id)
    return unique_ids


def precision_at_k(ranked_flags: List[bool], k: int) -> float:
    if k <= 0:
        return 0.0
    return sum(1 for f in ranked_flags[:k] if f) / k


def recall_at_k(ranked_flags: List[bool], relevant_total: int, k: int) -> float:
    if k <= 0 or relevant_total == 0:
        return 0.0
    return sum(1 for f in ranked_flags[:k] if f) / relevant_total


def reciprocal_rank(ranked_flags: List[bool]) -> float:
    for rank, flag in enumerate(ranked_flags, start=1):
        if flag:
            return 1.0 / rank
    return 0.0


def dcg_at_k(scores: List[float], k: int) -> float:
    if k <= 0 or not scores:
        return 0.0
    k = min(k, len(scores))
    return sum(scores[i] / math.log2(i + 2) for i in range(k))


def ndcg_at_k(ranked_flags: List[bool], relevant_total: int, k: int) -> float:
    if k <= 0:
        return 1.0
    rel = [1.0 if f else 0.0 for f in ranked_flags[:k]]
    dcg = dcg_at_k(rel, k)
    idcg = dcg_at_k([1.0] * min(relevant_total, k), k)
    if idcg == 0:
        return 1.0
    return dcg / idcg


def compute_case_metrics(ranked_flags: List[bool], relevant_total: int) -> Dict[str, float]:
    metrics = {}
    for k in K_VALUES:
        metrics[f"precision_at_{k}"] = round(precision_at_k(ranked_flags, k), 4)
        metrics[f"recall_at_{k}"] = round(recall_at_k(ranked_flags, relevant_total, k), 4)
        metrics[f"ndcg_at_{k}"] = round(ndcg_at_k(ranked_flags, relevant_total, k), 4)
    metrics["reciprocal_rank"] = round(reciprocal_rank(ranked_flags), 4)
    return metrics


def macro_average(per_case: List[Dict[str, Any]]) -> Dict[str, float]:
    if not per_case:
        return {}
    keys = per_case[0]["metrics"].keys()
    return {
        key: round(statistics.mean([e["metrics"][key] for e in per_case]), 4)
        for key in keys
    }


# ---------------------------------------------------------------------------
# Pipeline builder
# ---------------------------------------------------------------------------

def build_shared_components(qdrant_client):
    vector_repository = VectorRepository.__new__(VectorRepository)
    vector_repository.collection_name = settings.QDRANT_COLLECTION
    vector_repository.client = qdrant_client
    vector_repository.embedding_model = EmbeddingModel()

    chunk_repository = ReadOnlyChunkRepository()

    dense_retrieval = DenseRetrievalService(vector_repository=vector_repository)
    sparse_retrieval = SparseRetrievalService(chunk_repository=chunk_repository)
    hybrid_retrieval = HybridRetrievalService(
        dense_retrieval=dense_retrieval,
        sparse_retrieval=sparse_retrieval,
        rrf_k=60,
    )
    return hybrid_retrieval


def build_reranker(arm_config):
    """Build the reranker for an arm. Returns (reranker, error_or_None)."""
    if arm_config["model_name"] is None:
        return IdentityReranker(), None
    try:
        reranker = CrossEncoderRerankingService(
            model_name=arm_config["model_name"],
        )
        # Force-load now so download/load errors surface here, not mid-run
        reranker._load_model()
        return reranker, None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def build_pipeline(hybrid_retrieval, reranker):
    return RetrievalPipeline(
        query_understanding=QueryUnderstanding(),
        query_rewriter=QueryRewriter(),
        hybrid_retrieval=hybrid_retrieval,
        metadata_filtering=MetadataFilteringService(),
        reranker=reranker,
        context_constructor=ContextConstructionService(),
    )


# ---------------------------------------------------------------------------
# Unit validation
# ---------------------------------------------------------------------------

def validate_with_manual_examples() -> List[Dict[str, Any]]:
    tests = []

    # IdentityReranker preserves order
    reranker = IdentityReranker()
    chunks = [
        {"chunk_id": "a", "tenant_id": "t1", "text": "x"},
        {"chunk_id": "b", "tenant_id": "t1", "text": "y"},
        {"chunk_id": "c", "tenant_id": "t1", "text": "z"},
    ]
    out = reranker.rerank(query="q", chunks=chunks, tenant_id="t1", top_k=10)
    ids = [c["chunk_id"] for c in out]
    tests.append({"name": "IdentityReranker preserves order",
                  "expected": ["a", "b", "c"], "actual": ids,
                  "pass": ids == ["a", "b", "c"]})

    # IdentityReranker sets descending rerank_score
    scores = [c["rerank_score"] for c in out]
    tests.append({"name": "IdentityReranker descending rerank_score",
                  "expected": True, "actual": scores == sorted(scores, reverse=True),
                  "pass": scores == sorted(scores, reverse=True)})

    # IdentityReranker tenant isolation
    mixed = [
        {"chunk_id": "a", "tenant_id": "t1", "text": "x"},
        {"chunk_id": "b", "tenant_id": "t2", "text": "y"},
    ]
    out2 = reranker.rerank(query="q", chunks=mixed, tenant_id="t1")
    tests.append({"name": "IdentityReranker tenant isolation",
                  "expected": ["a"], "actual": [c["chunk_id"] for c in out2],
                  "pass": [c["chunk_id"] for c in out2] == ["a"]})

    # IdentityReranker does not mutate input
    original_scores = [c.get("rerank_score") for c in chunks]
    reranker.rerank(query="q", chunks=chunks, tenant_id="t1")
    after = [c.get("rerank_score") for c in chunks]
    tests.append({"name": "IdentityReranker no input mutation",
                  "expected": original_scores, "actual": after,
                  "pass": original_scores == after})

    # IdentityReranker top_k truncation
    out3 = reranker.rerank(query="q", chunks=chunks, tenant_id="t1", top_k=2)
    tests.append({"name": "IdentityReranker top_k truncation",
                  "expected": 2, "actual": len(out3), "pass": len(out3) == 2})

    # Standard metric checks (same as prior tasks)
    flags = [True, False, True]
    p3 = precision_at_k(flags, 3)
    tests.append({"name": "P@3: 2/3", "expected": round(2/3, 6),
                  "actual": round(p3, 6), "pass": abs(p3 - 2/3) < 1e-9})
    rr = reciprocal_rank([False, True])
    tests.append({"name": "RR: rank 2", "expected": 0.5,
                  "actual": round(rr, 6), "pass": abs(rr - 0.5) < 1e-9})
    nd = ndcg_at_k([False, True], relevant_total=1, k=2)
    exp = 1.0 / math.log2(3)
    tests.append({"name": "NDCG@2: rank 2", "expected": round(exp, 6),
                  "actual": round(nd, 6), "pass": abs(nd - exp) < 1e-9})

    return tests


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
    print(f"Loaded {len(cases)} cases: {len(evaluable_cases)} evaluable, "
          f"{len(excluded_cases)} excluded")

    print("\n========== 3. CONNECT READ-ONLY ==========")
    qdrant_client = QdrantClient(
        url=settings.QDRANT_URL,
        api_key=settings.QDRANT_API_KEY,
        timeout=30,
    )
    if not qdrant_client.collection_exists(settings.QDRANT_COLLECTION):
        raise RuntimeError(f"Collection {settings.QDRANT_COLLECTION} does not exist.")
    info = qdrant_client.get_collection(settings.QDRANT_COLLECTION)
    print(f"Qdrant collection: {settings.QDRANT_COLLECTION} "
          f"({info.points_count} points)")

    hybrid_retrieval = build_shared_components(qdrant_client)
    print("Shared hybrid retrieval built (read-only).")

    arm_results: List[Dict[str, Any]] = []
    skipped_arms: List[Dict[str, str]] = []

    try:
        for arm_cfg in RERANKER_ARMS:
            arm_name = arm_cfg["arm"]
            print(f"\n========== ARM: {arm_name} ({arm_cfg['role']}) ==========")
            if arm_cfg["model_name"]:
                print(f"  Model: {arm_cfg['model_name']}")

            reranker, load_error = build_reranker(arm_cfg)
            if load_error:
                print(f"  SKIPPED: {load_error}")
                skipped_arms.append({
                    "arm": arm_name, "role": arm_cfg["role"],
                    "model_name": arm_cfg["model_name"], "error": load_error,
                })
                continue

            pipeline = build_pipeline(hybrid_retrieval, reranker)

            filtered_per_case: List[Dict[str, Any]] = []
            reranked_per_case: List[Dict[str, Any]] = []
            start = time.time()
            skipped_count = 0
            failed_count = 0

            for idx, case in enumerate(evaluable_cases, 1):
                try:
                    result = pipeline.run(
                        query=case.question,
                        tenant_id=case.tenant_id,
                        top_k=RETRIEVAL_TOP_K,
                    )
                except Exception as exc:
                    failed_count += 1
                    print(f"  [{idx}/{len(evaluable_cases)}] {case.case_id}: "
                          f"ERROR {type(exc).__name__}: {exc}")
                    continue

                if result.get("status") == "skipped":
                    skipped_count += 1
                    filtered_ids: List[str] = []
                    reranked_ids: List[str] = []
                else:
                    filtered_ids = extract_chunk_ids(result.get("filtered_chunks", []))
                    reranked_ids = extract_chunk_ids(result.get("reranked_chunks", []))

                relevant_set = {str(r) for r in case.relevant_chunk_ids}
                relevant_total = len(relevant_set)

                filt_flags = [cid in relevant_set for cid in filtered_ids]
                rank_flags = [cid in relevant_set for cid in reranked_ids]

                filtered_per_case.append({
                    "case_id": case.case_id,
                    "retrieved_count": len(filtered_ids),
                    "relevant_total": relevant_total,
                    "metrics": compute_case_metrics(filt_flags, relevant_total),
                })
                reranked_per_case.append({
                    "case_id": case.case_id,
                    "retrieved_count": len(reranked_ids),
                    "relevant_total": relevant_total,
                    "metrics": compute_case_metrics(rank_flags, relevant_total),
                })

            elapsed = time.time() - start
            filt_macro = macro_average(filtered_per_case)
            rank_macro = macro_average(reranked_per_case)

            print(f"\n  {arm_name}: {len(reranked_per_case)} evaluated, "
                  f"{skipped_count} skipped, {failed_count} failed, {elapsed:.1f}s")
            print(f"  filtered macro: P@1={filt_macro.get('precision_at_1')} "
                  f"MRR={filt_macro.get('reciprocal_rank')} "
                  f"NDCG@10={filt_macro.get('ndcg_at_10')}")
            print(f"  reranked  macro: P@1={rank_macro.get('precision_at_1')} "
                  f"MRR={rank_macro.get('reciprocal_rank')} "
                  f"NDCG@10={rank_macro.get('ndcg_at_10')}")

            arm_results.append({
                "arm": arm_name,
                "role": arm_cfg["role"],
                "model_name": arm_cfg["model_name"],
                "filtered_metrics": {"macro": filt_macro, "per_case": filtered_per_case},
                "reranked_metrics": {"macro": rank_macro, "per_case": reranked_per_case},
                "skipped_cases": skipped_count,
                "failed_cases": failed_count,
                "execution_time_seconds": round(elapsed, 3),
            })

    finally:
        qdrant_client.close()
        close_database_connection()
        print("\nConnections closed.")

    if not arm_results:
        raise RuntimeError("No reranker arm produced results.")

    print("\n========== 4. SELECT BEST ARM ==========")
    best = max(
        arm_results,
        key=lambda r: (
            r["reranked_metrics"]["macro"].get("ndcg_at_10") or 0,
            r["reranked_metrics"]["macro"].get("reciprocal_rank") or 0,
        ),
    )
    print(f"Best arm (reranked): {best['arm']} "
          f"(NDCG@10={best['reranked_metrics']['macro'].get('ndcg_at_10')}, "
          f"MRR={best['reranked_metrics']['macro'].get('reciprocal_rank')})")

    ranked = sorted(
        arm_results,
        key=lambda r: (
            r["reranked_metrics"]["macro"].get("ndcg_at_10") or 0,
            r["reranked_metrics"]["macro"].get("reciprocal_rank") or 0,
        ),
        reverse=True,
    )
    print("\n  Ranking (reranked):")
    for i, r in enumerate(ranked, 1):
        fm = r["filtered_metrics"]["macro"]
        rm = r["reranked_metrics"]["macro"]
        print(f"    {i}. {r['arm']} ({r['role']}): "
              f"rerank NDCG@10={rm.get('ndcg_at_10')} MRR={rm.get('reciprocal_rank')} | "
              f"filtered NDCG@10={fm.get('ndcg_at_10')} MRR={fm.get('reciprocal_rank')}")

    if skipped_arms:
        print(f"\n  Skipped arms ({len(skipped_arms)}):")
        for s in skipped_arms:
            print(f"    - {s['arm']}: {s['error']}")

    print("\n========== 5. SAVE REPORTS ==========")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = OUTPUT_DIR / f"reranking_{timestamp}.json"
    csv_path = OUTPUT_DIR / f"reranking_{timestamp}.csv"

    report = {
        "evaluation": "Reranking Comparison",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "benchmark_path": str(BENCHMARK_PATH),
        "retrieval_fixed": "hybrid (rrf_k=60)",
        "arms_tested": [a["arm"] for a in RERANKER_ARMS],
        "evaluation_points": ["filtered (pre-rerank, reference)",
                              "reranked (post-rerank)"],
        "relevance": "relevant_chunk_ids (production index)",
        "read_only": True,
        "database_writes": False,
        "unit_validation": {"all_passed": all_passed, "tests": tests},
        "statistics": {
            "total_cases": len(cases),
            "evaluable_cases": len(evaluable_cases),
            "excluded_insufficient_info": len(excluded_cases),
        },
        "results": arm_results,
        "arms_skipped": skipped_arms,
        "best_arm": {
            "arm": best["arm"],
            "role": best["role"],
            "model_name": best["model_name"],
            "selection_metric": "reranked ndcg_at_10 (tiebreak: reranked mrr)",
            "reranked_ndcg_at_10": best["reranked_metrics"]["macro"].get("ndcg_at_10"),
            "reranked_mrr": best["reranked_metrics"]["macro"].get("reciprocal_rank"),
            "filtered_ndcg_at_10": best["filtered_metrics"]["macro"].get("ndcg_at_10"),
            "filtered_mrr": best["filtered_metrics"]["macro"].get("reciprocal_rank"),
        },
    }

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    # CSV: one row per arm × evaluation point
    csv_fields = [
        "arm", "role", "model_name", "evaluation_point",
        "precision_at_1", "recall_at_1", "ndcg_at_1",
        "precision_at_3", "recall_at_3", "ndcg_at_3",
        "precision_at_5", "recall_at_5", "ndcg_at_5",
        "precision_at_10", "recall_at_10", "ndcg_at_10",
        "mrr", "execution_time_seconds",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for r in arm_results:
            for point_name, point_key in (("filtered", "filtered_metrics"),
                                          ("reranked", "reranked_metrics")):
                m = r[point_key]["macro"]
                row = {
                    "arm": r["arm"],
                    "role": r["role"],
                    "model_name": r["model_name"] or "",
                    "evaluation_point": point_name,
                    "mrr": m.get("reciprocal_rank"),
                    "execution_time_seconds": r["execution_time_seconds"],
                }
                for k in K_VALUES:
                    row[f"precision_at_{k}"] = m.get(f"precision_at_{k}")
                    row[f"recall_at_{k}"] = m.get(f"recall_at_{k}")
                    row[f"ndcg_at_{k}"] = m.get(f"ndcg_at_{k}")
                writer.writerow(row)

    print(f"  JSON report: {json_path}")
    print(f"  CSV report:  {csv_path}")
    print("\nEVALUATION COMPLETED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
