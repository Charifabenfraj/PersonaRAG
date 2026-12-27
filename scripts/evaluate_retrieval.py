"""
PersonaRAG - Retrieval Strategy Comparison.

Compares three retrieval strategies on the benchmark dataset:
- dense_only   : Qdrant vector search (cosine, MiniLM embeddings)
- sparse_only  : BM25 Okapi over MongoDB chunks
- hybrid       : Reciprocal Rank Fusion of dense + sparse (k=60)

Each strategy runs through the full RetrievalPipeline (query understanding,
rewriting, metadata filtering, cross-encoder reranking). Metrics are computed
at two evaluation points from the same run:
- candidate : pure retrieval output (before filtering/reranking)
- reranked  : end-to-end output (after cross-encoder reranking)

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
import traceback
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
OUTPUT_DIR = PROJECT_ROOT / "reports" / "retrieval_comparisons"

K_VALUES = [1, 3, 5, 10]
RETRIEVAL_TOP_K = max(K_VALUES)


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


class DenseOnlyAdapter:
    """Dense-only strategy shim for RetrievalPipeline.hybrid_retrieval slot."""

    def __init__(self, dense_retrieval):
        self.dense_retrieval = dense_retrieval

    def search(self, query, tenant_id, top_k=5,
               dense_top_k=None, sparse_top_k=None, document_id=None):
        return self.dense_retrieval.search(
            query=query, tenant_id=tenant_id, top_k=top_k,
            document_id=document_id,
        )


class SparseOnlyAdapter:
    """Sparse-only strategy shim for RetrievalPipeline.hybrid_retrieval slot."""

    def __init__(self, sparse_retrieval):
        self.sparse_retrieval = sparse_retrieval

    def search(self, query, tenant_id, top_k=5,
               dense_top_k=None, sparse_top_k=None, document_id=None):
        return self.sparse_retrieval.search(
            query=query, tenant_id=tenant_id, top_k=top_k,
            document_id=document_id,
        )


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
    """Compute all metrics for one case from ranked relevance flags."""
    metrics = {}
    for k in K_VALUES:
        metrics[f"precision_at_{k}"] = round(precision_at_k(ranked_flags, k), 4)
        metrics[f"recall_at_{k}"] = round(recall_at_k(ranked_flags, relevant_total, k), 4)
        metrics[f"ndcg_at_{k}"] = round(ndcg_at_k(ranked_flags, relevant_total, k), 4)
    metrics["reciprocal_rank"] = round(reciprocal_rank(ranked_flags), 4)
    return metrics


def macro_average(per_case: List[Dict[str, Any]]) -> Dict[str, float]:
    """Macro-average the 'metrics' dict across cases."""
    if not per_case:
        return {}
    keys = per_case[0]["metrics"].keys()
    macro = {}
    for key in keys:
        vals = [e["metrics"][key] for e in per_case]
        macro[key] = round(statistics.mean(vals), 4)
    return macro


# ---------------------------------------------------------------------------
# Pipeline builders
# ---------------------------------------------------------------------------

def build_shared_components(qdrant_client):
    """Build read-only repositories and retrieval services (shared across strategies)."""
    vector_repository = VectorRepository.__new__(VectorRepository)
    vector_repository.collection_name = settings.QDRANT_COLLECTION
    vector_repository.client = qdrant_client
    vector_repository.embedding_model = EmbeddingModel()

    chunk_repository = ReadOnlyChunkRepository()

    dense_retrieval = DenseRetrievalService(vector_repository=vector_repository)
    sparse_retrieval = SparseRetrievalService(chunk_repository=chunk_repository)

    return dense_retrieval, sparse_retrieval


def build_pipeline(strategy_name, dense_retrieval, sparse_retrieval):
    """Build a RetrievalPipeline with the given retrieval strategy."""
    if strategy_name == "dense_only":
        retrieval = DenseOnlyAdapter(dense_retrieval)
    elif strategy_name == "sparse_only":
        retrieval = SparseOnlyAdapter(sparse_retrieval)
    elif strategy_name == "hybrid":
        retrieval = HybridRetrievalService(
            dense_retrieval=dense_retrieval,
            sparse_retrieval=sparse_retrieval,
            rrf_k=60,
        )
    else:
        raise ValueError(f"Unknown strategy: {strategy_name}")

    return RetrievalPipeline(
        query_understanding=QueryUnderstanding(),
        query_rewriter=QueryRewriter(),
        hybrid_retrieval=retrieval,
        metadata_filtering=MetadataFilteringService(),
        reranker=CrossEncoderRerankingService(),
        context_constructor=ContextConstructionService(),
    )


# ---------------------------------------------------------------------------
# Unit validation
# ---------------------------------------------------------------------------

def validate_with_manual_examples() -> List[Dict[str, Any]]:
    tests = []

    # extract_chunk_ids preserves order, dedupes, prefers chunk_id
    chunks = [
        {"chunk_id": "a", "id": "x"},
        {"chunk_id": "b", "id": "y"},
        {"chunk_id": "a", "id": "z"},  # dup
        {"id": "c"},                   # fallback to id
    ]
    ids = extract_chunk_ids(chunks)
    tests.append({"name": "extract_chunk_ids: order + dedupe + fallback",
                  "expected": ["a", "b", "c"], "actual": ids,
                  "pass": ids == ["a", "b", "c"]})

    # P@K / R@K / RR / NDCG (same hand examples as prior tasks)
    flags = [True, False, True]
    p3 = precision_at_k(flags, 3)
    tests.append({"name": "P@3: 2/3", "expected": round(2/3, 6),
                  "actual": round(p3, 6), "pass": abs(p3 - 2/3) < 1e-9})
    r2 = recall_at_k(flags, relevant_total=2, k=2)
    tests.append({"name": "R@2: 1 of 2", "expected": 0.5,
                  "actual": round(r2, 6), "pass": abs(r2 - 0.5) < 1e-9})
    rr = reciprocal_rank([False, True])
    tests.append({"name": "RR: rank 2", "expected": 0.5,
                  "actual": round(rr, 6), "pass": abs(rr - 0.5) < 1e-9})
    nd = ndcg_at_k([False, True], relevant_total=1, k=2)
    exp = 1.0 / math.log2(3)
    tests.append({"name": "NDCG@2: rank 2", "expected": round(exp, 6),
                  "actual": round(nd, 6), "pass": abs(nd - exp) < 1e-9})

    # Adapter swallows dense_top_k/sparse_top_k kwargs
    class FakeDense:
        def search(self, query, tenant_id, top_k=5, document_id=None, score_threshold=None):
            return [{"chunk_id": "d1"}]
    adapter = DenseOnlyAdapter(FakeDense())
    try:
        result = adapter.search(query="q", tenant_id="t", top_k=3,
                                dense_top_k=6, sparse_top_k=6, document_id=None)
        ok = result == [{"chunk_id": "d1"}]
    except TypeError:
        ok = False
    tests.append({"name": "DenseOnlyAdapter swallows extra kwargs",
                  "expected": True, "actual": ok, "pass": ok})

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

    dense_retrieval, sparse_retrieval = build_shared_components(qdrant_client)
    print("Shared components built (read-only).")

    strategies = ["dense_only", "sparse_only", "hybrid"]
    strategy_results: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []

    try:
        for strategy_name in strategies:
            print(f"\n========== STRATEGY: {strategy_name} ==========")
            pipeline = build_pipeline(strategy_name, dense_retrieval, sparse_retrieval)

            candidate_per_case: List[Dict[str, Any]] = []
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
                    candidate_ids: List[str] = []
                    reranked_ids: List[str] = []
                else:
                    candidate_ids = extract_chunk_ids(result.get("candidate_chunks", []))
                    reranked_ids = extract_chunk_ids(result.get("reranked_chunks", []))

                relevant_ids = [str(r) for r in case.relevant_chunk_ids]
                relevant_set = set(relevant_ids)
                relevant_total = len(relevant_set)

                cand_flags = [cid in relevant_set for cid in candidate_ids]
                rank_flags = [cid in relevant_set for cid in reranked_ids]

                candidate_per_case.append({
                    "case_id": case.case_id,
                    "retrieved_count": len(candidate_ids),
                    "relevant_total": relevant_total,
                    "metrics": compute_case_metrics(cand_flags, relevant_total),
                })
                reranked_per_case.append({
                    "case_id": case.case_id,
                    "retrieved_count": len(reranked_ids),
                    "relevant_total": relevant_total,
                    "metrics": compute_case_metrics(rank_flags, relevant_total),
                })

                m = candidate_per_case[-1]["metrics"]
                print(f"  [{idx}/{len(evaluable_cases)}] {case.case_id}: "
                      f"cand P@1={m['precision_at_1']} R@1={m['recall_at_1']} "
                      f"(retrieved={len(candidate_ids)})")

            elapsed = time.time() - start
            cand_macro = macro_average(candidate_per_case)
            rank_macro = macro_average(reranked_per_case)

            print(f"\n  {strategy_name} totals: {len(candidate_per_case)} evaluated, "
                  f"{skipped_count} skipped, {failed_count} failed, {elapsed:.1f}s")
            print(f"  candidate macro: P@1={cand_macro.get('precision_at_1')} "
                  f"MRR={cand_macro.get('reciprocal_rank')} "
                  f"NDCG@10={cand_macro.get('ndcg_at_10')}")
            print(f"  reranked  macro: P@1={rank_macro.get('precision_at_1')} "
                  f"MRR={rank_macro.get('reciprocal_rank')} "
                  f"NDCG@10={rank_macro.get('ndcg_at_10')}")

            strategy_results.append({
                "strategy": strategy_name,
                "candidate_metrics": {
                    "macro": cand_macro,
                    "per_case": candidate_per_case,
                },
                "reranked_metrics": {
                    "macro": rank_macro,
                    "per_case": reranked_per_case,
                },
                "skipped_cases": skipped_count,
                "failed_cases": failed_count,
                "execution_time_seconds": round(elapsed, 3),
            })

    finally:
        qdrant_client.close()
        close_database_connection()
        print("\nConnections closed.")

    if not strategy_results:
        raise RuntimeError("No strategy produced results.")

    print("\n========== 4. SELECT BEST STRATEGY ==========")
    # Primary: candidate NDCG@10 (pure retrieval), tiebreak: candidate MRR
    best = max(
        strategy_results,
        key=lambda r: (
            r["candidate_metrics"]["macro"].get("ndcg_at_10") or 0,
            r["candidate_metrics"]["macro"].get("reciprocal_rank") or 0,
        ),
    )
    print(f"Best strategy (pure retrieval): {best['strategy']} "
          f"(NDCG@10={best['candidate_metrics']['macro'].get('ndcg_at_10')}, "
          f"MRR={best['candidate_metrics']['macro'].get('reciprocal_rank')})")

    ranked = sorted(
        strategy_results,
        key=lambda r: (
            r["candidate_metrics"]["macro"].get("ndcg_at_10") or 0,
            r["candidate_metrics"]["macro"].get("reciprocal_rank") or 0,
        ),
        reverse=True,
    )
    print("\n  Ranking (candidate / pure retrieval):")
    for i, r in enumerate(ranked, 1):
        cm = r["candidate_metrics"]["macro"]
        rm = r["reranked_metrics"]["macro"]
        print(f"    {i}. {r['strategy']}: "
              f"cand NDCG@10={cm.get('ndcg_at_10')} MRR={cm.get('reciprocal_rank')} | "
              f"rerank NDCG@10={rm.get('ndcg_at_10')} MRR={rm.get('reciprocal_rank')}")

    print("\n========== 5. SAVE REPORTS ==========")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = OUTPUT_DIR / f"retrieval_{timestamp}.json"
    csv_path = OUTPUT_DIR / f"retrieval_{timestamp}.csv"

    report = {
        "evaluation": "Retrieval Strategy Comparison",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "benchmark_path": str(BENCHMARK_PATH),
        "strategies_tested": strategies,
        "evaluation_points": ["candidate (pure retrieval)", "reranked (end-to-end)"],
        "relevance": "relevant_chunk_ids (production index)",
        "read_only": True,
        "database_writes": False,
        "unit_validation": {"all_passed": all_passed, "tests": tests},
        "statistics": {
            "total_cases": len(cases),
            "evaluable_cases": len(evaluable_cases),
            "excluded_insufficient_info": len(excluded_cases),
        },
        "results": strategy_results,
        "best_strategy": {
            "strategy": best["strategy"],
            "selection_metric": "candidate ndcg_at_10 (tiebreak: candidate mrr)",
            "candidate_ndcg_at_10": best["candidate_metrics"]["macro"].get("ndcg_at_10"),
            "candidate_mrr": best["candidate_metrics"]["macro"].get("reciprocal_rank"),
            "reranked_ndcg_at_10": best["reranked_metrics"]["macro"].get("ndcg_at_10"),
            "reranked_mrr": best["reranked_metrics"]["macro"].get("reciprocal_rank"),
        },
    }

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    # CSV: one row per strategy × evaluation point
    csv_fields = [
        "strategy", "evaluation_point",
        "precision_at_1", "recall_at_1", "ndcg_at_1",
        "precision_at_3", "recall_at_3", "ndcg_at_3",
        "precision_at_5", "recall_at_5", "ndcg_at_5",
        "precision_at_10", "recall_at_10", "ndcg_at_10",
        "mrr", "execution_time_seconds",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for r in strategy_results:
            for point_name, point_key in (("candidate", "candidate_metrics"),
                                          ("reranked", "reranked_metrics")):
                m = r[point_key]["macro"]
                row = {
                    "strategy": r["strategy"],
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
