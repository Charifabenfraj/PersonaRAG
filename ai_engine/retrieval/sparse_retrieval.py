
import re
from typing import Any

from rank_bm25 import BM25Okapi


class SparseRetrievalService:
    """
    Sparse retrieval using BM25Okapi.

    Retrieves relevant chunks from MongoDB while enforcing
    tenant isolation.
    """

    def __init__(self, chunk_repository: Any):
        if chunk_repository is None:
            raise ValueError("chunk_repository is required")

        self.chunk_repository = chunk_repository

    @staticmethod
    def tokenize(text: str) -> list[str]:
        """
        Normalize and tokenize text.

        Supports Latin, Arabic and accented characters.
        """
        if not isinstance(text, str):
            raise ValueError("Text must be a string")

        return re.findall(r"\w+", text.lower(), flags=re.UNICODE)

    def search(
        self,
        query: str,
        tenant_id: str,
        top_k: int = 5,
        document_id: str | None = None,
    ) -> list[dict]:
        """
        Search tenant-specific chunks using BM25.
        """

        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id must be a non-empty string")

        if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k <= 0:
            raise ValueError("top_k must be a positive integer")

        query_tokens = self.tokenize(query)

        if not query_tokens:
            return []

        chunks = self.chunk_repository.get_chunks_by_tenant(
            tenant_id=tenant_id.strip(),
            document_id=document_id,
        )

        if not isinstance(chunks, list):
            raise ValueError("Repository must return a list")

        if not chunks:
            return []

        valid_chunks = []

        for chunk in chunks:
            if not isinstance(chunk, dict):
                continue

            text = chunk.get("text")

            if not isinstance(text, str) or not text.strip():
                continue

            tokens = self.tokenize(text)

            if tokens:
                valid_chunks.append((chunk, tokens))

        if not valid_chunks:
            return []

        corpus = [tokens for _, tokens in valid_chunks]

        bm25 = BM25Okapi(corpus)

        scores = bm25.get_scores(query_tokens)

        results = []

        for (chunk, _), score in zip(valid_chunks, scores):
            results.append({
                **chunk,
                "score": float(score),
            })

        results.sort(
            key=lambda item: item["score"],
            reverse=True,
        )

        return [
            result
            for result in results[:top_k]
            if result["score"] > 0
        ]
