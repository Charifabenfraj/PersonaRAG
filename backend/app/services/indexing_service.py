
import hashlib
from uuid import NAMESPACE_URL, uuid5


from ai_engine.chunking.recursive_chunker import RecursiveChunker
from ai_engine.chunking.semantic_chunker import SemanticChunker

from backend.app.repositories.chunk_repository import ChunkRepository
from backend.app.repositories.document_content_repository import (
    DocumentContentRepository,
)
from backend.app.repositories.vector_repository import VectorRepository


class IndexingService:
    """
    Coordinate document chunking and vector indexing.

    Data flow:
        Document content
        -> Chunking
        -> MongoDB chunks
        -> Qdrant vectors

    All operations are scoped to one tenant and one document.
    """

    ALLOWED_STRATEGIES = {"recursive", "semantic"}

    def __init__(
        self,
        content_repository=None,
        chunk_repository=None,
        vector_repository=None,
        recursive_chunker=None,
        semantic_chunker=None,
    ):
        # Dependencies can be injected for isolated unit testing.
        self.content_repository = (
            content_repository or DocumentContentRepository()
        )

        self.chunk_repository = (
            chunk_repository or ChunkRepository()
        )

        self.vector_repository = (
            vector_repository or VectorRepository()
        )

        self.recursive_chunker = recursive_chunker
        self.semantic_chunker = semantic_chunker

    @staticmethod
    def _validate_scope(document_id, tenant_id):
        """Validate the document and tenant identifiers."""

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

    @staticmethod
    def _normalize_pages(content):
        """
        Retrieve cleaned pages while preserving page numbers.

        Fallback order:
            1. cleaned_pages
            2. pages
            3. cleaned_text
            4. text
        """

        pages = content.get("cleaned_pages")

        if not pages:
            pages = content.get("pages")

        if pages:
            if not isinstance(pages, list):
                raise ValueError("Document pages must be a list.")

            normalized = []

            for page in pages:
                if isinstance(page, dict):
                    number = page.get("number")
                    text = page.get("text")
                else:
                    number = getattr(page, "number", None)
                    text = getattr(page, "text", None)

                if (
                    not isinstance(number, int)
                    or isinstance(number, bool)
                    or number < 1
                ):
                    raise ValueError(
                        "Every page must have a positive page number."
                    )

                if not isinstance(text, str):
                    raise ValueError(
                        "Every page must contain text as a string."
                    )

                normalized.append({
                    "number": number,
                    "text": text,
                })

            return normalized

        text = content.get("cleaned_text")

        if not isinstance(text, str) or not text.strip():
            text = content.get("text")

        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                "No usable document content is available for indexing."
            )

        return [{
            "number": 1,
            "text": text,
        }]

    def _get_chunker(self, strategy):
        """Return the chunker associated with the requested strategy."""

        if strategy == "recursive":
            if self.recursive_chunker is None:
                self.recursive_chunker = RecursiveChunker()

            return self.recursive_chunker

        if strategy == "semantic":
            if self.semantic_chunker is None:
                self.semantic_chunker = SemanticChunker()

            return self.semantic_chunker

        raise ValueError(
            f"Unsupported chunking strategy: {strategy}"
        )

    @staticmethod
    def _stable_chunk_id(
        tenant_id,
        document_id,
        strategy,
        chunk_index,
        text,
    ):
        """
        Generate a deterministic ID for identical indexed content.

        This makes retries of the same indexing operation idempotent.
        """

        content_hash = hashlib.sha256(
            text.encode("utf-8")
        ).hexdigest()

        identifier = (
            f"{tenant_id}:"
            f"{document_id}:"
            f"{strategy}:"
            f"{chunk_index}:"
            f"{content_hash}"
        )

        return str(uuid5(NAMESPACE_URL, identifier))

    @staticmethod
    def _get_token_count(chunker, text):
        """Count tokens using the existing chunker's tokenizer."""

        if hasattr(chunker, "_token_count"):
            return chunker._token_count(text)

        if hasattr(chunker, "recursive_chunker"):
            return chunker.recursive_chunker._token_count(text)

        return 0

    def _build_chunk_records(
        self,
        chunks,
        chunker,
        tenant_id,
        document_id,
        strategy,
    ):
        """Convert Chunk objects into repository-compatible dictionaries."""

        records = []

        for chunk in chunks:
            metadata = dict(chunk.metadata or {})

            source_pages = metadata.get("source_pages", [])

            if not isinstance(source_pages, list):
                raise ValueError(
                    "Chunk source_pages must be a list."
                )

            token_count = self._get_token_count(
                chunker,
                chunk.text,
            )

            metadata.update({
                "tenant_id": tenant_id,
                "document_id": document_id,
                "chunk_index": chunk.index,
                "source_pages": source_pages,
                "token_count": token_count,
                "chunking_strategy": strategy,
            })

            records.append({
                "chunk_id": self._stable_chunk_id(
                    tenant_id,
                    document_id,
                    strategy,
                    chunk.index,
                    chunk.text,
                ),
                "chunk_index": chunk.index,
                "text": chunk.text,
                "token_count": token_count,
                "source_pages": source_pages,
                "chunking_strategy": strategy,
                "metadata": metadata,
            })

        return records

    def _check_existing_index(
        self,
        document_id,
        tenant_id,
        records,
        strategy,
    ):
        """
        Avoid unsafe replacement of an existing index.

        An identical existing index is treated as a successful retry.
        A different index requires a dedicated replacement operation.
        """

        existing_chunks = self.chunk_repository.get_chunks(
            document_id,
            tenant_id,
        )

        existing_vectors = (
            self.vector_repository.count_document_vectors(
                document_id,
                tenant_id,
            )
        )

        if not existing_chunks and existing_vectors == 0:
            return False

        if len(existing_chunks) != len(records):
            raise RuntimeError(
                "An existing or incomplete index was found. "
                "Safe reindexing must be performed separately."
            )

        if existing_vectors != len(records):
            raise RuntimeError(
                "MongoDB and Qdrant contain different numbers of chunks. "
                "Index consistency must be restored before reindexing."
            )

        existing_by_index = {
            chunk["chunk_index"]: chunk
            for chunk in existing_chunks
        }

        for record in records:
            existing = existing_by_index.get(
                record["chunk_index"]
            )

            if existing is None:
                raise RuntimeError(
                    "Existing index does not match the requested index."
                )

            if (
                existing["chunk_id"] != record["chunk_id"]
                or existing["text"] != record["text"]
                or existing["chunking_strategy"] != strategy
            ):
                raise RuntimeError(
                    "Document content or chunking strategy has changed. "
                    "A safe reindex operation is required."
                )

        return True

    def index_document(
        self,
        document_id,
        tenant_id,
        strategy="recursive",
    ):
        """
        Chunk and index a document for one tenant.

        Returns indexing statistics.
        """

        self._validate_scope(document_id, tenant_id)

        if strategy not in self.ALLOWED_STRATEGIES:
            raise ValueError(
                "strategy must be 'recursive' or 'semantic'."
            )

        # 1. Retrieve tenant-scoped document content.
        content = self.content_repository.get_content(
            document_id,
            tenant_id,
        )

        if content is None:
            raise ValueError(
                "Document content was not found for this tenant."
            )

        # 2. Prepare source pages.
        pages = self._normalize_pages(content)

        # 3. Select the chunking strategy.
        chunker = self._get_chunker(strategy)

        # 4. Generate chunks.
        chunks = chunker.chunk_pages(
            pages=pages,
            document_id=document_id,
            tenant_id=tenant_id,
            document_metadata=content.get("metadata", {}),
        )

        if not chunks:
            raise ValueError(
                "Chunking produced no usable chunks."
            )

        # 5. Convert chunks into repository-compatible records.
        records = self._build_chunk_records(
            chunks=chunks,
            chunker=chunker,
            tenant_id=tenant_id,
            document_id=document_id,
            strategy=strategy,
        )

        # 6. Detect identical retries or unsafe replacements.
        already_indexed = self._check_existing_index(
            document_id,
            tenant_id,
            records,
            strategy,
        )

        if already_indexed:
            return {
                "status": "already_indexed",
                "document_id": document_id,
                "tenant_id": tenant_id,
                "strategy": strategy,
                "chunk_count": len(records),
                "vector_count": len(records),
            }

        mongo_saved = False

        try:
            # 7. Persist chunks in MongoDB.
            self.chunk_repository.save_chunks(
                document_id=document_id,
                tenant_id=tenant_id,
                chunks=records,
                chunking_strategy=strategy,
            )

            mongo_saved = True

            # 8. Generate embeddings and index in Qdrant.
            vector_count = self.vector_repository.upsert_chunks(
                document_id=document_id,
                tenant_id=tenant_id,
                chunks=records,
                chunking_strategy=strategy,
            )

            if vector_count != len(records):
                raise RuntimeError(
                    "Qdrant indexed a different number of vectors "
                    "than the number of generated chunks."
                )

            return {
                "status": "indexed",
                "document_id": document_id,
                "tenant_id": tenant_id,
                "strategy": strategy,
                "chunk_count": len(records),
                "vector_count": vector_count,
            }

        except Exception:
            # 9. Compensate partial writes for a first-time indexing.
            try:
                self.vector_repository.delete_document_vectors(
                    document_id,
                    tenant_id,
                )
            except Exception:
                pass

            if mongo_saved:
                try:
                    self.chunk_repository.delete_chunks(
                        document_id,
                        tenant_id,
                    )
                except Exception:
                    pass

            raise
