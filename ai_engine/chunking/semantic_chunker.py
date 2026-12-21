
import re
from uuid import uuid4
from typing import Any

import numpy as np
from sentence_transformers import SentenceTransformer

from ai_engine.chunking.chunk_models import Chunk
from ai_engine.chunking.recursive_chunker import RecursiveChunker


class SemanticChunker:
    """Split text into semantically coherent chunks."""

    MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION = 384

    def __init__(
        self,
        chunk_size: int = 200,
        chunk_overlap: int = 30,
        similarity_percentile: float = 90.0,
        min_semantic_distance: float = 0.90,
        model=None,
        recursive_chunker=None,
    ):
        # Validate chunk size.
        if (
            not isinstance(chunk_size, int)
            or isinstance(chunk_size, bool)
            or chunk_size <= 0
        ):
            raise ValueError(
                "chunk_size must be a positive integer."
            )

        # Validate overlap.
        if (
            not isinstance(chunk_overlap, int)
            or isinstance(chunk_overlap, bool)
            or chunk_overlap < 0
            or chunk_overlap >= chunk_size
        ):
            raise ValueError(
                "chunk_overlap must be >= 0 and smaller than chunk_size."
            )

        # Validate percentile.
        if (
            not isinstance(similarity_percentile, (int, float))
            or isinstance(similarity_percentile, bool)
            or not 0 < similarity_percentile <= 100
        ):
            raise ValueError(
                "similarity_percentile must be between 0 and 100."
            )

        # Validate minimum semantic distance.
        if (
            not isinstance(min_semantic_distance, (int, float))
            or isinstance(min_semantic_distance, bool)
            or not 0 <= min_semantic_distance <= 2
        ):
            raise ValueError(
                "min_semantic_distance must be between 0 and 2."
            )

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.similarity_percentile = float(similarity_percentile)
        self.min_semantic_distance = float(min_semantic_distance)

        # Reuse the recursive chunker for tokenization and size control.
        self.recursive_chunker = recursive_chunker or RecursiveChunker(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

        # Load the embedding model.
        self.model = model or SentenceTransformer(
            self.MODEL_NAME,
            device="cpu",
        )

        # Verify embedding dimensions.
        if (
            self.model.get_embedding_dimension()
            != self.EMBEDDING_DIMENSION
        ):
            raise ValueError(
                f"Expected {self.EMBEDDING_DIMENSION}-dimensional embeddings."
            )

    def _split_sentences(self, text: str) -> list[str]:
        """Split text into sentences while supporting multiple languages."""

        if not isinstance(text, str):
            raise TypeError("text must be a string.")

        text = text.strip()

        if not text:
            return []

        sentences = re.split(
            r"(?<=[.!?؟。])\s+",
            text,
        )

        return [
            sentence.strip()
            for sentence in sentences
            if sentence.strip()
        ]

    def _token_count(self, text: str) -> int:
        """Count tokens using the recursive chunker's tokenizer."""

        return self.recursive_chunker._token_count(text)

    def _get_semantic_distances(
        self,
        sentences: list[str],
    ) -> list[float]:
        """Calculate cosine distances between consecutive sentences."""

        if len(sentences) < 2:
            return []

        embeddings = self.model.encode(
            sentences,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

        embeddings = np.asarray(
            embeddings,
            dtype=np.float32,
        )

        if (
            embeddings.ndim != 2
            or embeddings.shape[1] != self.EMBEDDING_DIMENSION
        ):
            raise ValueError(
                "The embedding model returned an invalid shape."
            )

        # Cosine distance = 1 - cosine similarity.
        similarities = np.sum(
            embeddings[:-1] * embeddings[1:],
            axis=1,
        )

        distances = 1.0 - similarities

        # Protect against small floating-point errors.
        distances = np.clip(distances, 0.0, 2.0)

        return distances.tolist()

    def _get_breakpoints(
        self,
        distances: list[float],
    ) -> set[int]:
        """
        Detect meaningful semantic boundaries.

        A boundary must satisfy both:
        - The percentile-based threshold.
        - The minimum semantic distance.
        """

        if not distances:
            return set()

        percentile_threshold = float(
            np.percentile(
                distances,
                self.similarity_percentile,
            )
        )

        threshold = max(
            percentile_threshold,
            self.min_semantic_distance,
        )

        return {
            index + 1
            for index, distance in enumerate(distances)
            if distance >= threshold
        }

    def split_text(self, text: str) -> list[str]:
        """
        Create semantic chunks while preserving topic boundaries.

        Semantic groups are processed independently.
        RecursiveChunker handles token limits and overlap inside each group.
        """

        if not isinstance(text, str):
            raise TypeError("text must be a string.")

        if not text.strip():
            return []

        sentences = self._split_sentences(text)

        if not sentences:
            return []

        # A single sentence cannot have an inter-sentence boundary.
        # Let the recursive chunker handle long sentences.
        if len(sentences) == 1:
            return self.recursive_chunker.split_text(
                sentences[0]
            )

        # Calculate semantic distances.
        distances = self._get_semantic_distances(sentences)

        # Detect meaningful topic boundaries.
        breakpoints = self._get_breakpoints(distances)

        # Build semantic groups.
        groups = []
        current_group = []

        for index, sentence in enumerate(sentences):

            if current_group and index in breakpoints:
                groups.append(current_group)
                current_group = []

            current_group.append(sentence)

        if current_group:
            groups.append(current_group)

        # Process every semantic group independently.
        # Different semantic groups must never be merged.
        chunks = []

        for group in groups:
            group_text = " ".join(group)

            group_chunks = self.recursive_chunker.split_text(
                group_text
            )

            chunks.extend(group_chunks)

        # RecursiveChunker already applies the configured overlap.
        # Do not apply overlap again across semantic group boundaries.
        return chunks

    @staticmethod
    def _get_page_value(page: Any, key: str):
        """Read a page attribute from either a dictionary or an object."""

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
        """Chunk document pages and preserve source metadata."""

        if (
            not isinstance(document_id, str)
            or not document_id.strip()
        ):
            raise ValueError("document_id is required.")

        if (
            not isinstance(tenant_id, str)
            or not tenant_id.strip()
        ):
            raise ValueError("tenant_id is required.")

        if not isinstance(pages, list):
            raise TypeError("pages must be a list.")

        if (
            document_metadata is not None
            and not isinstance(document_metadata, dict)
        ):
            raise TypeError(
                "document_metadata must be a dictionary."
            )

        chunks = []
        global_index = 0

        for page in pages:

            page_number = self._get_page_value(
                page,
                "number",
            )

            page_text = self._get_page_value(
                page,
                "text",
            )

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
                    "chunking_strategy": "semantic",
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
