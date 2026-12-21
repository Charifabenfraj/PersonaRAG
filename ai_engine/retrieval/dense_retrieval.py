
from backend.app.repositories.vector_repository import VectorRepository


class DenseRetrievalService:
    """
    Perform tenant-safe dense vector retrieval.

    Data flow:
        User query
        -> VectorRepository
        -> Qdrant similarity search
        -> Ranked chunks
    """

    def __init__(self, vector_repository=None):
        """
        Initialize the service.

        Dependency injection allows isolated unit testing.
        """
        self.vector_repository = (
            vector_repository or VectorRepository()
        )

    @staticmethod
    def _validate_inputs(
        query,
        tenant_id,
        top_k,
        document_id,
        score_threshold,
    ):
        """Validate retrieval parameters."""

        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string.")

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id must be a non-empty string.")

        if (
            isinstance(top_k, bool)
            or not isinstance(top_k, int)
            or top_k <= 0
        ):
            raise ValueError("top_k must be a positive integer.")

        if document_id is not None:
            if (
                not isinstance(document_id, str)
                or not document_id.strip()
            ):
                raise ValueError(
                    "document_id must be a non-empty string."
                )

        if score_threshold is not None:
            if (
                isinstance(score_threshold, bool)
                or not isinstance(score_threshold, (int, float))
                or not 0 <= score_threshold <= 1
            ):
                raise ValueError(
                    "score_threshold must be between 0 and 1."
                )

    def retrieve(
        self,
        query,
        tenant_id,
        top_k=5,
        document_id=None,
        score_threshold=None,
    ):
        """
        Retrieve the most relevant chunks for a query.

        Args:
            query: User's search query.
            tenant_id: Mandatory tenant scope.
            top_k: Maximum number of results.
            document_id: Optional document restriction.
            score_threshold: Optional minimum cosine similarity.

        Returns:
            A list of ranked chunks with similarity scores.
        """

        self._validate_inputs(
            query=query,
            tenant_id=tenant_id,
            top_k=top_k,
            document_id=document_id,
            score_threshold=score_threshold,
        )

        results = self.vector_repository.search(
            query_text=query.strip(),
            tenant_id=tenant_id.strip(),
            limit=top_k,
            document_id=document_id,
            score_threshold=score_threshold,
        )

        if not isinstance(results, list):
            raise RuntimeError(
                "VectorRepository.search() must return a list."
            )

        return results
    def search(
        self,
        query,
        tenant_id,
        top_k=5,
        document_id=None,
        score_threshold=None,
    ):
        """
        Compatibility method used by HybridRetrievalService.
        Delegates to the existing retrieve method.
        """

        return self.retrieve(
            query=query,
            tenant_id=tenant_id,
            top_k=top_k,
            document_id=document_id,
            score_threshold=score_threshold,
        )
