
from uuid import uuid4
from typing import Any

from transformers import AutoTokenizer

from ai_engine.chunking.chunk_models import Chunk


class RecursiveChunker:
    """
    Recursive token-based text splitter.

    Priority:
    paragraphs -> lines -> sentences -> spaces -> tokens.

    Default configuration:
    - 200 tokens per chunk
    - 30 tokens overlap
    """

    MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

    DEFAULT_SEPARATORS = (
        "\n\n",
        "\n",
        ". ",
        "? ",
        "! ",
        "; ",
        ": ",
        " ",
        "",
    )

    def __init__(
        self,
        chunk_size: int = 200,
        chunk_overlap: int = 30,
        separators: tuple[str, ...] | None = None,
        tokenizer=None,
    ):
        if not isinstance(chunk_size, int) or isinstance(chunk_size, bool):
            raise ValueError("chunk_size must be an integer.")

        if not isinstance(chunk_overlap, int) or isinstance(chunk_overlap, bool):
            raise ValueError("chunk_overlap must be an integer.")

        if chunk_size <= 0:
            raise ValueError("chunk_size must be greater than zero.")

        if chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError(
                "chunk_overlap must be between zero and chunk_size - 1."
            )

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators or self.DEFAULT_SEPARATORS

        # Load the tokenizer associated with MiniLM.
        self.tokenizer = tokenizer or AutoTokenizer.from_pretrained(
            self.MODEL_NAME,
            use_fast=True,
        )

        if not self.tokenizer.is_fast:
            raise ValueError(
                "A fast tokenizer is required for character offsets."
            )

        self.backend_tokenizer = self.tokenizer.backend_tokenizer

        # Disable inherited tokenizer truncation and padding.
        self.backend_tokenizer.no_truncation()
        self.backend_tokenizer.no_padding()
    def _token_count(self, text: str) -> int:
        """Count tokens without adding special model tokens."""
        if not text:
            return 0

        encoded = self.backend_tokenizer.encode(
            text,
            add_special_tokens=False,
        )

        return len(encoded.ids)

    def _last_tokens(self, text: str, count: int) -> str:
        """Return the text corresponding to the last N tokens."""
        if count <= 0 or not text:
            return ""

        encoded = self.backend_tokenizer.encode(
            text,
            add_special_tokens=False,
        )

        offsets = encoded.offsets

        if not offsets:
            return ""

        start_index = max(0, len(offsets) - count)
        start_char = offsets[start_index][0]

        return text[start_char:]

    def split_text(self, text: str) -> list[str]:
        """Split text into token-limited chunks with token overlap."""
        if not isinstance(text, str):
            raise TypeError("text must be a string.")

        if not text.strip():
            return []

        splits = self._recursive_split(
            text,
            list(self.separators),
        )

        return self._merge_splits(splits)

    def _recursive_split(
        self,
        text: str,
        separators: list[str],
    ) -> list[str]:
        if self._token_count(text) <= self.chunk_size:
            return [text]

        if not separators:
            return self._split_by_tokens(text)

        separator = separators[0]
        remaining = separators[1:]

        if separator == "":
            return self._split_by_tokens(text)

        if separator not in text:
            return self._recursive_split(text, remaining)

        parts = text.split(separator)

        # Keep separators attached to their preceding text.
        pieces = [
            part + separator
            for part in parts[:-1]
        ]

        if parts[-1]:
            pieces.append(parts[-1])

        result = []

        for piece in pieces:
            if not piece:
                continue

            if self._token_count(piece) > self.chunk_size:
                result.extend(
                    self._recursive_split(piece, remaining)
                )
            else:
                result.append(piece)

        return result

    def _split_by_tokens(self, text: str) -> list[str]:
        """Fallback: split directly using tokenizer character offsets."""
        encoded = self.backend_tokenizer.encode(
            text,
            add_special_tokens=False,
        )

        offsets = encoded.offsets

        if not offsets:
            return []

        chunks = []
        step = self.chunk_size - self.chunk_overlap

        for start in range(0, len(offsets), step):
            end = min(start + self.chunk_size, len(offsets))

            start_char = offsets[start][0]
            end_char = offsets[end - 1][1]

            chunk_text = text[start_char:end_char]

            if chunk_text.strip():
                chunks.append(chunk_text)

            if end == len(offsets):
                break

        return chunks

    def _merge_splits(self, splits: list[str]) -> list[str]:
        """Merge recursive pieces while respecting token limits."""
        chunks = []
        current = ""

        for piece in splits:
            if not piece:
                continue

            if self._token_count(piece) > self.chunk_size:
                raise ValueError(
                    "Internal error: a split exceeds chunk_size."
                )

            if not current:
                current = piece
                continue

            combined = current + piece

            if self._token_count(combined) <= self.chunk_size:
                current = combined
                continue

            chunks.append(current)

            overlap = self._last_tokens(
                current,
                self.chunk_overlap,
            )

            # Keep overlap plus the next piece within the token limit.
            available = max(
                0,
                self.chunk_size - self._token_count(piece),
            )

            if self._token_count(overlap) > available:
                overlap = self._last_tokens(overlap, available)

            current = overlap + piece

        if current:
            chunks.append(current)

        return chunks

    @staticmethod
    def _get_page_value(page: Any, key: str):
        if isinstance(page, dict):
            return page.get(key)

        return getattr(page, key, None)

    def chunk_pages(
        self,
        pages: list,
        document_id: str,
        tenant_id: str,
        document_metadata: dict | None = None,
    ) -> list[Chunk]:
        """
        Chunk pages independently while preserving source metadata.
        """
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("document_id is required.")

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required.")

        if not isinstance(pages, list):
            raise TypeError("pages must be a list.")

        if document_metadata is not None and not isinstance(
            document_metadata,
            dict,
        ):
            raise TypeError("document_metadata must be a dictionary.")

        chunks = []
        global_index = 0

        for page in pages:
            page_number = self._get_page_value(page, "number")
            page_text = self._get_page_value(page, "text")

            if (
                not isinstance(page_number, int)
                or isinstance(page_number, bool)
                or page_number < 1
            ):
                raise ValueError(
                    "Every page must have a positive page number."
                )

            if not isinstance(page_text, str):
                raise TypeError(
                    "Every page must contain text as a string."
                )

            page_chunks = self.split_text(page_text)

            for chunk_text in page_chunks:
                metadata = {
                    "tenant_id": tenant_id,
                    "document_id": document_id,
                    "chunk_index": global_index,
                    "source_pages": [page_number],
                    "start_page": page_number,
                    "end_page": page_number,
                }

                if document_metadata:
                    metadata["document_metadata"] = (
                        document_metadata.copy()
                    )

                chunks.append(
                    Chunk(
                        chunk_id=str(uuid4()),
                        index=global_index,
                        text=chunk_text,
                        metadata=metadata,
                    )
                )

                global_index += 1

        return chunks
