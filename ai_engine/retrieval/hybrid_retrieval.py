
from typing import Any


class HybridRetrievalService:
    """
    Hybrid retrieval combining dense and sparse search
    using Reciprocal Rank Fusion (RRF).
    """

    def __init__(
        self,
        dense_retrieval: Any,
        sparse_retrieval: Any,
        rrf_k: int = 60,
    ):
        if dense_retrieval is None:
            raise ValueError("dense_retrieval is required")

        if sparse_retrieval is None:
            raise ValueError("sparse_retrieval is required")

        if (
            not isinstance(rrf_k, int)
            or isinstance(rrf_k, bool)
            or rrf_k <= 0
        ):
            raise ValueError("rrf_k must be a positive integer")

        self.dense_retrieval = dense_retrieval
        self.sparse_retrieval = sparse_retrieval
        self.rrf_k = rrf_k

    @staticmethod
    def _get_chunk_id(chunk: dict) -> str:
        """
        Extract a stable chunk identifier.
        """

        chunk_id = chunk.get("chunk_id")

        if chunk_id is None:
            chunk_id = chunk.get("_id")

        if chunk_id is None:
            raise ValueError("Each chunk must have chunk_id or _id")

        return str(chunk_id)

    def reciprocal_rank_fusion(
        self,
        dense_results: list[dict],
        sparse_results: list[dict],
    ) -> list[dict]:
        """
        Merge two ranked result lists using RRF.

        RRF score = sum(1 / (rrf_k + rank))
        """

        if not isinstance(dense_results, list):
            raise ValueError("dense_results must be a list")

        if not isinstance(sparse_results, list):
            raise ValueError("sparse_results must be a list")

        fused_results = {}

        result_sources = [
            ("dense", dense_results),
            ("sparse", sparse_results),
        ]

        for source_name, results in result_sources:

            seen_in_source = set()

            for rank, chunk in enumerate(results, start=1):

                if not isinstance(chunk, dict):
                    continue

                chunk_id = self._get_chunk_id(chunk)

                if chunk_id in seen_in_source:
                    continue

                seen_in_source.add(chunk_id)

                if chunk_id not in fused_results:
                    fused_results[chunk_id] = {
                        **chunk,
                        "chunk_id": chunk_id,
                        "rrf_score": 0.0,
                        "sources": [],
                    }

                fused_results[chunk_id]["rrf_score"] += (
                    1.0 / (self.rrf_k + rank)
                )

                if source_name not in fused_results[chunk_id]["sources"]:
                    fused_results[chunk_id]["sources"].append(source_name)

                # Preserve metadata from the first occurrence.
                for key, value in chunk.items():
                    if key not in fused_results[chunk_id]:
                        fused_results[chunk_id][key] = value

        ranked_results = sorted(
            fused_results.values(),
            key=lambda item: item["rrf_score"],
            reverse=True,
        )

        return ranked_results

    def search(
        self,
        query: str,
        tenant_id: str,
        top_k: int = 5,
        dense_top_k: int | None = None,
        sparse_top_k: int | None = None,
        document_id: str | None = None,
    ) -> list[dict]:
        """
        Execute dense and sparse retrieval,
        then merge their results using RRF.
        """

        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id must be a non-empty string")

        if (
            not isinstance(top_k, int)
            or isinstance(top_k, bool)
            or top_k <= 0
        ):
            raise ValueError("top_k must be a positive integer")

        if dense_top_k is None:
            dense_top_k = top_k * 2

        if sparse_top_k is None:
            sparse_top_k = top_k * 2

        for name, value in [
            ("dense_top_k", dense_top_k),
            ("sparse_top_k", sparse_top_k),
        ]:
            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or value <= 0
            ):
                raise ValueError(f"{name} must be a positive integer")

        dense_results = self.dense_retrieval.search(
            query=query,
            tenant_id=tenant_id.strip(),
            top_k=dense_top_k,
            document_id=document_id,
        )

        sparse_results = self.sparse_retrieval.search(
            query=query,
            tenant_id=tenant_id.strip(),
            top_k=sparse_top_k,
            document_id=document_id,
        )

        fused_results = self.reciprocal_rank_fusion(
            dense_results=dense_results,
            sparse_results=sparse_results,
        )

        return fused_results[:top_k]
