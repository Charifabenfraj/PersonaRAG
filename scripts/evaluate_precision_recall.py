"""
PersonaRAG - Precision@K and Recall@K Evaluation.

Read-only evaluation using the existing retrieval pipeline.
No MongoDB or Qdrant indexes are created.
"""

import csv
import json
import statistics
import traceback
from datetime import datetime, timezone
from pathlib import Path

from bson import ObjectId
from qdrant_client import QdrantClient

from ai_evaluation.benchmark_loader import load_from_jsonl

from ai_engine.embeddings.embedding_model import EmbeddingModel
from ai_engine.retrieval.query_understanding import QueryUnderstanding

# IMPORTANT: The actual class name is QueryRewriter.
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
OUTPUT_DIR = PROJECT_ROOT / "reports" / "precision_recall"

K_VALUES = [1, 3, 5, 10]
RETRIEVAL_TOP_K = max(K_VALUES)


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

        return [
            self._serialize_chunk(chunk)
            for chunk in cursor
        ]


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


def calculate_metrics(retrieved_ids, relevant_ids, k):
    """Calculate Precision@K and Recall@K."""

    retrieved = list(dict.fromkeys(retrieved_ids))
    relevant = set(relevant_ids)

    top_k = retrieved[:k]
    hits = len(set(top_k) & relevant)

    precision = hits / k
    recall = hits / len(relevant) if relevant else None

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4) if recall is not None else None,
        "hits": hits,
    }


def build_read_only_pipeline(qdrant_client):
    """Build retrieval pipeline using injected repository dependencies."""

    vector_repository = VectorRepository.__new__(VectorRepository)

    vector_repository.collection_name = settings.QDRANT_COLLECTION
    vector_repository.client = qdrant_client
    vector_repository.embedding_model = EmbeddingModel()

    chunk_repository = ReadOnlyChunkRepository()

    dense_retrieval = DenseRetrievalService(
        vector_repository=vector_repository
    )

    sparse_retrieval = SparseRetrievalService(
        chunk_repository=chunk_repository
    )

    hybrid_retrieval = HybridRetrievalService(
        dense_retrieval=dense_retrieval,
        sparse_retrieval=sparse_retrieval,
        rrf_k=60,
    )

    pipeline = RetrievalPipeline(
        query_understanding=QueryUnderstanding(),
        query_rewriter=QueryRewriter(),
        hybrid_retrieval=hybrid_retrieval,
        metadata_filtering=MetadataFilteringService(),
        reranker=CrossEncoderRerankingService(),
        context_constructor=ContextConstructionService(),
    )

    return pipeline


def main():
    qdrant_client = None
    results = []

    try:
        print("\n========== 1. BENCHMARK LOADING ==========")

        if not BENCHMARK_PATH.exists():
            raise FileNotFoundError(
                f"Benchmark not found: {BENCHMARK_PATH}"
            )

        cases, load_stats = load_from_jsonl(BENCHMARK_PATH)

        if load_stats.get("error"):
            raise RuntimeError(
                f"Benchmark loading failed: {load_stats['error']}"
            )

        if not cases:
            raise RuntimeError("No benchmark cases found.")

        if load_stats.get("records_skipped", 0) > 0:
            raise RuntimeError(
                "Some benchmark records were skipped. "
                "Please validate the dataset first."
            )

        for case in cases:
            if not case.tenant_id or not case.tenant_id.strip():
                raise ValueError(
                    f"Missing tenant_id in {case.case_id}"
                )

        print(f"Loaded benchmark cases: {len(cases)}")

        print("\n========== 2. QDRANT CONNECTION ==========")

        qdrant_client = QdrantClient(
            url=settings.QDRANT_URL,
            api_key=settings.QDRANT_API_KEY,
            timeout=30,
        )

        if not qdrant_client.collection_exists(
            settings.QDRANT_COLLECTION
        ):
            raise RuntimeError(
                f"Collection not found: {settings.QDRANT_COLLECTION}"
            )

        collection_info = qdrant_client.get_collection(
            settings.QDRANT_COLLECTION
        )

        print(f"Collection: {settings.QDRANT_COLLECTION}")
        print(f"Points count: {collection_info.points_count}")

        print("\n========== 3. PIPELINE INITIALIZATION ==========")

        pipeline = build_read_only_pipeline(qdrant_client)

        print("Pipeline initialized successfully.")

        print("\n========== 4. RETRIEVAL EVALUATION ==========")

        for index, case in enumerate(cases, start=1):
            print(
                f"\n[{index}/{len(cases)}] "
                f"{case.case_id}"
            )
            print(f"Question: {case.question}")

            try:
                pipeline_result = pipeline.run(
                    query=case.question,
                    tenant_id=case.tenant_id,
                    top_k=RETRIEVAL_TOP_K,
                )

                reranked_chunks = pipeline_result.get(
                    "reranked_chunks", []
                )

                retrieved_ids = extract_chunk_ids(reranked_chunks)

                relevant_ids = list(
                    dict.fromkeys(
                        str(chunk_id)
                        for chunk_id in (case.relevant_chunk_ids or [])
                    )
                )

                insufficient = (
                    case.category == "insufficient_info"
                    or not relevant_ids
                )

                metrics = {}

                if not insufficient:
                    for k in K_VALUES:
                        calculated = calculate_metrics(
                            retrieved_ids,
                            relevant_ids,
                            k,
                        )

                        metrics[f"precision_at_{k}"] = (
                            calculated["precision"]
                        )
                        metrics[f"recall_at_{k}"] = (
                            calculated["recall"]
                        )

                record = {
                    "case_id": case.case_id,
                    "tenant_id": case.tenant_id,
                    "category": case.category,
                    "difficulty": case.difficulty,
                    "question": case.question,
                    "retrieval_status": pipeline_result.get(
                        "status", "unknown"
                    ),
                    "retrieved_count": len(retrieved_ids),
                    "retrieved_chunk_ids": retrieved_ids,
                    "relevant_chunk_ids": relevant_ids,
                    "is_insufficient_info": insufficient,
                    "abstention_check": (
                        {
                            "no_chunks_retrieved": (
                                len(retrieved_ids) == 0
                            ),
                            "retrieved_count": len(retrieved_ids),
                        }
                        if insufficient else None
                    ),
                    "metrics": metrics,
                    "error": None,
                }

                results.append(record)

                print(f"Retrieved chunks: {len(retrieved_ids)}")

                if metrics:
                    print(f"Metrics: {metrics}")
                else:
                    print("Insufficient-information case: separate evaluation.")

            except Exception as case_error:
                print(f"ERROR in {case.case_id}: {case_error}")

                results.append({
                    "case_id": case.case_id,
                    "tenant_id": case.tenant_id,
                    "category": case.category,
                    "difficulty": case.difficulty,
                    "question": case.question,
                    "retrieval_status": "error",
                    "retrieved_count": 0,
                    "retrieved_chunk_ids": [],
                    "relevant_chunk_ids": [
                        str(x) for x in (case.relevant_chunk_ids or [])
                    ],
                    "is_insufficient_info": (
                        case.category == "insufficient_info"
                    ),
                    "abstention_check": None,
                    "metrics": {},
                    "error": str(case_error),
                    "traceback": traceback.format_exc(),
                })

        print("\n========== 5. METRIC AGGREGATION ==========")

        evaluable_results = [
            r for r in results
            if not r["is_insufficient_info"] and r["error"] is None
        ]

        insufficient_results = [
            r for r in results
            if r["is_insufficient_info"] and r["error"] is None
        ]

        failed_results = [
            r for r in results
            if r["error"] is not None
        ]

        macro_averages = {}

        for k in K_VALUES:
            precision_values = [
                r["metrics"][f"precision_at_{k}"]
                for r in evaluable_results
            ]

            recall_values = [
                r["metrics"][f"recall_at_{k}"]
                for r in evaluable_results
            ]

            macro_averages[f"precision_at_{k}"] = (
                round(statistics.mean(precision_values), 4)
                if precision_values else None
            )

            macro_averages[f"recall_at_{k}"] = (
                round(statistics.mean(recall_values), 4)
                if recall_values else None
            )

        abstention_summary = {
            "total_cases": len(insufficient_results),
            "cases_with_no_chunks_retrieved": sum(
                r["abstention_check"]["no_chunks_retrieved"]
                for r in insufficient_results
            ),
            "cases_with_chunks_retrieved": sum(
                not r["abstention_check"]["no_chunks_retrieved"]
                for r in insufficient_results
            ),
        }

        print(f"Evaluable cases: {len(evaluable_results)}")
        print(f"Insufficient-info cases: {len(insufficient_results)}")
        print(f"Failed cases: {len(failed_results)}")
        print(f"Macro averages: {macro_averages}")
        print(f"Abstention summary: {abstention_summary}")

        print("\n========== 6. SAVE REPORTS ==========")

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(timezone.utc).strftime(
            "%Y%m%d_%H%M%S"
        )

        json_path = OUTPUT_DIR / f"precision_recall_{timestamp}.json"
        csv_path = OUTPUT_DIR / f"precision_recall_{timestamp}.csv"

        benchmark_stats_serializable = {
            key: value
            for key, value in load_stats.items()
            if key != "validation"
        }
        validation_obj = load_stats.get("validation")
        if validation_obj is not None and hasattr(validation_obj, "__dict__"):
            benchmark_stats_serializable["validation"] = {
                "is_valid": getattr(validation_obj, "is_valid", None),
                "error_count": len(getattr(validation_obj, "errors", [])),
                "warning_count": len(getattr(validation_obj, "warnings", [])),
            }
        elif validation_obj is not None:
            benchmark_stats_serializable["validation"] = str(validation_obj)

        report = {
            "evaluation": "Precision@K and Recall@K",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "benchmark_path": str(BENCHMARK_PATH),
            "benchmark_statistics": benchmark_stats_serializable,
            "total_cases": len(cases),
            "successful_cases": len(results) - len(failed_results),
            "evaluable_cases": len(evaluable_results),
            "insufficient_info_cases": len(insufficient_results),
            "failed_cases": len(failed_results),
            "k_values": K_VALUES,
            "retrieval_top_k": RETRIEVAL_TOP_K,
            "precision_denominator": "Fixed K, including when fewer than K results are returned",
            "macro_averages": macro_averages,
            "abstention_summary": abstention_summary,
            "results": results,
        }

        with json_path.open("w", encoding="utf-8") as file:
            json.dump(report, file, indent=2, ensure_ascii=False)

        csv_fields = [
            "case_id",
            "tenant_id",
            "category",
            "difficulty",
            "retrieval_status",
            "retrieved_count",
            "retrieved_chunk_ids",
            "relevant_chunk_ids",
            "is_insufficient_info",
            "precision_at_1",
            "recall_at_1",
            "precision_at_3",
            "recall_at_3",
            "precision_at_5",
            "recall_at_5",
            "precision_at_10",
            "recall_at_10",
            "error",
        ]

        with csv_path.open(
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=csv_fields,
            )

            writer.writeheader()

            for record in results:
                row = {
                    "case_id": record["case_id"],
                    "tenant_id": record["tenant_id"],
                    "category": record["category"],
                    "difficulty": record["difficulty"],
                    "retrieval_status": record["retrieval_status"],
                    "retrieved_count": record["retrieved_count"],
                    "retrieved_chunk_ids": json.dumps(
                        record["retrieved_chunk_ids"]
                    ),
                    "relevant_chunk_ids": json.dumps(
                        record["relevant_chunk_ids"]
                    ),
                    "is_insufficient_info": record["is_insufficient_info"],
                    "error": record["error"] or "",
                }

                row.update(record["metrics"])
                writer.writerow(row)

        print(f"JSON report: {json_path}")
        print(f"CSV report: {csv_path}")

        if failed_results:
            raise RuntimeError(
                f"{len(failed_results)} benchmark cases failed. "
                "The report was saved, but evaluation is incomplete."
            )

        print("\nEVALUATION COMPLETED SUCCESSFULLY.")

    finally:
        if qdrant_client is not None:
            qdrant_client.close()

        close_database_connection()


if __name__ == "__main__":
    main()
