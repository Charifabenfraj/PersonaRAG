
import math


class CrossEncoderRerankingService:
    """
    Rerank retrieved chunks using a multilingual Cross-Encoder.

    The model evaluates each (query, chunk_text) pair independently.
    Higher scores indicate greater relevance.
    """

    DEFAULT_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"

    def __init__(
        self,
        model=None,
        model_name=DEFAULT_MODEL,
        device="cpu",
        batch_size=16,
        max_length=512,
    ):
        if not isinstance(model_name, str) or not model_name.strip():
            raise ValueError("Model name must be a non-empty string")

        if not isinstance(device, str) or not device.strip():
            raise ValueError("Device must be a non-empty string")

        if (
            isinstance(batch_size, bool)
            or not isinstance(batch_size, int)
            or batch_size <= 0
        ):
            raise ValueError("Batch size must be a positive integer")

        if (
            isinstance(max_length, bool)
            or not isinstance(max_length, int)
            or max_length <= 0
        ):
            raise ValueError("Max length must be a positive integer")

        self.model = model
        self.model_name = model_name.strip()
        self.device = device.strip()
        self.batch_size = batch_size
        self.max_length = max_length

    def _load_model(self):
        """Load the Cross-Encoder only when it is first needed."""

        if self.model is None:
            try:
                from sentence_transformers import CrossEncoder

                self.model = CrossEncoder(
                    self.model_name,
                    device=self.device,
                    max_length=self.max_length,
                )

            except Exception as error:
                raise RuntimeError(
                    f"Could not load Cross-Encoder model "
                    f"'{self.model_name}': {error}"
                ) from error

        return self.model

    @staticmethod
    def _validate_scores(scores, expected_count):
        """Validate and normalize model predictions."""

        if hasattr(scores, "tolist"):
            scores = scores.tolist()

        if isinstance(scores, (int, float)) and not isinstance(scores, bool):
            scores = [scores]

        if not isinstance(scores, (list, tuple)):
            raise ValueError("Model predictions must be a list or tuple")

        if len(scores) != expected_count:
            raise ValueError(
                "Model prediction count does not match chunk count"
            )

        normalized = []

        for score in scores:
            if isinstance(score, bool):
                raise ValueError("Model returned an invalid score")

            try:
                score = float(score)
            except (TypeError, ValueError):
                raise ValueError("Model returned a non-numeric score")

            if not math.isfinite(score):
                raise ValueError("Model returned a non-finite score")

            normalized.append(score)

        return normalized

    def rerank(
        self,
        query,
        chunks,
        tenant_id,
        top_k=None,
        document_id=None,
    ):
        """
        Rerank chunks for a query while enforcing tenant isolation.

        Args:
            query: User question.
            chunks: Candidate chunks from retrieval.
            tenant_id: Mandatory tenant identifier.
            top_k: Optional maximum number of results.
            document_id: Optional document restriction.

        Returns:
            A new list of chunks sorted by rerank_score descending.
            Original chunk dictionaries are not modified.
        """

        # Validate query
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string")

        query = query.strip()

        # Validate tenant
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("Tenant ID must be a non-empty string")

        tenant_id = tenant_id.strip()

        # Validate candidate chunks
        if not isinstance(chunks, (list, tuple)):
            raise ValueError("Chunks must be a list or tuple")

        for chunk in chunks:
            if not isinstance(chunk, dict):
                raise ValueError("Every chunk must be a dictionary")

        # Validate top_k
        if top_k is not None:
            if (
                isinstance(top_k, bool)
                or not isinstance(top_k, int)
                or top_k <= 0
            ):
                raise ValueError("top_k must be a positive integer")

        # Validate optional document filter
        if document_id is not None:
            if not isinstance(document_id, str) or not document_id.strip():
                raise ValueError("Document ID must be a non-empty string")

            document_id = document_id.strip()

        # Enforce tenant and document isolation before model inference
        candidates = []

        for chunk in chunks:
            if chunk.get("tenant_id") != tenant_id:
                continue

            if (
                document_id is not None
                and chunk.get("document_id") != document_id
            ):
                continue

            text = chunk.get("text")

            if not isinstance(text, str) or not text.strip():
                raise ValueError(
                    "Every candidate chunk must contain non-empty text"
                )

            candidates.append(chunk)

        if not candidates:
            return []

        # Prepare query-text pairs
        pairs = [
            (query, chunk["text"])
            for chunk in candidates
        ]

        # Run Cross-Encoder inference
        model = self._load_model()

        try:
            raw_scores = model.predict(
                pairs,
                batch_size=self.batch_size,
                show_progress_bar=False,
            )
        except Exception as error:
            raise RuntimeError(
                f"Cross-Encoder prediction failed: {error}"
            ) from error

        scores = self._validate_scores(
            raw_scores,
            expected_count=len(candidates),
        )

        # Keep original chunks unchanged
        reranked = []

        for chunk, score in zip(candidates, scores):
            result = dict(chunk)
            result["rerank_score"] = score
            reranked.append(result)

        # Highest relevance score first
        reranked.sort(
            key=lambda item: item["rerank_score"],
            reverse=True,
        )

        if top_k is not None:
            reranked = reranked[:top_k]

        return reranked
