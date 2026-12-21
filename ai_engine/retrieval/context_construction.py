
import math
import re


class ContextConstructionService:
    """
    Build a clean, deduplicated and tenant-isolated context
    from retrieved and reranked chunks.
    """

    def __init__(
        self,
        max_tokens=3000,
        token_counter=None,
    ):
        if (
            isinstance(max_tokens, bool)
            or not isinstance(max_tokens, int)
            or max_tokens <= 0
        ):
            raise ValueError("max_tokens must be a positive integer")

        if token_counter is not None and not callable(token_counter):
            raise ValueError("token_counter must be callable")

        self.max_tokens = max_tokens
        self.token_counter = token_counter or self._estimate_tokens

    @staticmethod
    def _estimate_tokens(text):
        """
        Conservative approximation when no model tokenizer is supplied.

        For production, inject the tokenizer used by the target LLM.
        """

        if not isinstance(text, str):
            raise ValueError("Text must be a string")

        if not text:
            return 0

        return math.ceil(len(text) / 4)

    @staticmethod
    def _normalize_text(text):
        """Normalize text for duplicate detection."""

        return re.sub(r"\s+", " ", text).strip().casefold()

    @staticmethod
    def _validate_score(chunk):
        """Validate optional retrieval and reranking scores."""

        score = chunk.get(
            "rerank_score",
            chunk.get("score", 0.0),
        )

        if isinstance(score, bool):
            raise ValueError("Chunk score must be numeric")

        try:
            score = float(score)
        except (TypeError, ValueError):
            raise ValueError("Chunk score must be numeric")

        if not math.isfinite(score):
            raise ValueError("Chunk score must be finite")

        return score

    @staticmethod
    def _get_chunk_id(chunk):
        """Get a stable identifier for a chunk."""

        chunk_id = chunk.get("chunk_id", chunk.get("id"))

        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError("Every chunk must have a valid chunk ID")

        return chunk_id.strip()

    @staticmethod
    def _format_source(chunk):
        """Create a human-readable source reference."""

        document_id = chunk.get("document_id", "unknown")
        chunk_id = chunk.get("chunk_id", chunk.get("id", "unknown"))

        pages = chunk.get("source_pages", [])

        if not isinstance(pages, list):
            pages = []

        valid_pages = [
            page
            for page in pages
            if (
                isinstance(page, int)
                and not isinstance(page, bool)
                and page >= 0
            )
        ]

        if valid_pages:
            page_text = ", ".join(str(page) for page in valid_pages)
            return (
                f"Document: {document_id} | "
                f"Pages: {page_text} | "
                f"Chunk: {chunk_id}"
            )

        return f"Document: {document_id} | Chunk: {chunk_id}"

    def build_context(
        self,
        chunks,
        tenant_id,
        max_tokens=None,
        document_id=None,
    ):
        """
        Build the final context from retrieved chunks.

        Returns:
            {
                "context": str,
                "chunks": list,
                "sources": list,
                "total_tokens": int,
                "max_tokens": int
            }
        """

        # Validate tenant
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("Tenant ID must be a non-empty string")

        tenant_id = tenant_id.strip()

        # Validate chunks
        if not isinstance(chunks, (list, tuple)):
            raise ValueError("Chunks must be a list or tuple")

        for chunk in chunks:
            if not isinstance(chunk, dict):
                raise ValueError("Every chunk must be a dictionary")

        # Validate token budget
        if max_tokens is None:
            max_tokens = self.max_tokens

        if (
            isinstance(max_tokens, bool)
            or not isinstance(max_tokens, int)
            or max_tokens <= 0
        ):
            raise ValueError("max_tokens must be a positive integer")

        # Validate document filter
        if document_id is not None:
            if not isinstance(document_id, str) or not document_id.strip():
                raise ValueError("Document ID must be a non-empty string")

            document_id = document_id.strip()

        # Enforce tenant isolation and document scope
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
                    "Every selected chunk must contain non-empty text"
                )

            score = self._validate_score(chunk)
            chunk_id = self._get_chunk_id(chunk)

            candidates.append((chunk, score, chunk_id))

        # Sort by reranking score, highest first
        candidates.sort(
            key=lambda item: item[1],
            reverse=True,
        )

        selected = []
        sources = []
        seen_ids = set()
        seen_texts = set()

        context_parts = []

        for chunk, score, chunk_id in candidates:

            normalized_text = self._normalize_text(chunk["text"])

            # Remove duplicate IDs
            if chunk_id in seen_ids:
                continue

            # Remove duplicate content
            if normalized_text in seen_texts:
                continue

            source = self._format_source(chunk)

            section = (
                f"[{source}]\n"
                f"{chunk['text'].strip()}"
            )

            candidate_parts = context_parts + [section]
            candidate_context = "\n\n".join(candidate_parts)

            try:
                candidate_token_count = self.token_counter(
                    candidate_context
                )
            except Exception as error:
                raise ValueError(
                    f"Token counting failed: {error}"
                ) from error

            if (
                isinstance(candidate_token_count, bool)
                or not isinstance(candidate_token_count, int)
                or candidate_token_count < 0
            ):
                raise ValueError(
                    "Token counter must return a non-negative integer"
                )

            # Skip chunks that exceed the budget.
            # Continue checking smaller candidates.
            if candidate_token_count > max_tokens:
                continue

            selected_chunk = dict(chunk)
            selected_chunk["rerank_score"] = score
            selected_chunk["source"] = source

            selected.append(selected_chunk)
            sources.append({
                "chunk_id": chunk_id,
                "document_id": chunk.get("document_id"),
                "source_pages": chunk.get("source_pages", []),
                "source": source,
            })

            context_parts.append(section)
            seen_ids.add(chunk_id)
            seen_texts.add(normalized_text)

        final_context = "\n\n".join(context_parts)

        try:
            total_tokens = self.token_counter(final_context)
        except Exception as error:
            raise ValueError(
                f"Token counting failed: {error}"
            ) from error

        return {
            "context": final_context,
            "chunks": selected,
            "sources": sources,
            "total_tokens": total_tokens,
            "max_tokens": max_tokens,
        }
