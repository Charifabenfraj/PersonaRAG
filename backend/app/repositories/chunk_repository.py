
from datetime import datetime, timezone

from bson import ObjectId
from pymongo import UpdateOne

from backend.app.core.database import get_database


class ChunkRepository:
    """MongoDB repository for document chunks and their metadata."""

    def __init__(self):
        self.collection = get_database()["chunks"]

        self.collection.create_index(
            [
                ("tenant_id", 1),
                ("document_id", 1),
                ("chunk_id", 1),
            ],
            unique=True,
            name="unique_tenant_document_chunk",
        )

        self.collection.create_index(
            [
                ("tenant_id", 1),
                ("document_id", 1),
                ("chunk_index", 1),
            ],
            unique=True,
            name="unique_tenant_document_chunk_index",
        )

    @staticmethod
    def _to_object_id(document_id: str):
        """Validate and convert a document ID."""

        if not isinstance(document_id, str) or not ObjectId.is_valid(document_id):
            raise ValueError("Invalid document ID")

        return ObjectId(document_id)

    @staticmethod
    def _serialize_chunk(chunk: dict) -> dict:
        """Convert a MongoDB chunk into a JSON-friendly dictionary."""

        chunk = dict(chunk)
        chunk["id"] = str(chunk.pop("_id"))
        chunk["document_id"] = str(chunk["document_id"])

        return chunk

    @staticmethod
    def _validate_chunk(chunk):
        """Validate the required chunk fields."""

        if isinstance(chunk, dict):
            data = chunk
        else:
            data = {
                "chunk_id": getattr(chunk, "chunk_id", None),
                "chunk_index": getattr(
                    chunk,
                    "chunk_index",
                    getattr(chunk, "index", None),
                ),
                "text": getattr(chunk, "text", None),
                "metadata": getattr(chunk, "metadata", {}),
            }

        chunk_id = data.get("chunk_id")
        chunk_index = data.get("chunk_index", data.get("index"))
        text = data.get("text")
        metadata = data.get("metadata", {})

        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError("Chunk ID must be a non-empty string")

        if (
            isinstance(chunk_index, bool)
            or not isinstance(chunk_index, int)
            or chunk_index < 0
        ):
            raise ValueError("Chunk index must be a non-negative integer")

        if not isinstance(text, str) or not text.strip():
            raise ValueError("Chunk text must be a non-empty string")

        if not isinstance(metadata, dict):
            raise ValueError("Chunk metadata must be a dictionary")

        return {
            "chunk_id": chunk_id.strip(),
            "chunk_index": chunk_index,
            "text": text,
            "metadata": metadata,
        }

    @staticmethod
    def _validate_scope(document_id, tenant_id):
        """Validate tenant and document scope."""

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("Tenant ID must be a non-empty string")

        return ObjectId.is_valid(document_id)

    def _prepare_chunks(
        self,
        chunks,
        chunking_strategy,
    ):
        """Validate and normalize all chunks before writing."""

        if not isinstance(chunks, (list, tuple)) or not chunks:
            raise ValueError("Chunks must be a non-empty list or tuple")

        if (
            not isinstance(chunking_strategy, str)
            or not chunking_strategy.strip()
        ):
            raise ValueError("Chunking strategy must be a non-empty string")

        validated = []
        seen_ids = set()
        seen_indexes = set()

        for chunk in chunks:
            data = self._validate_chunk(chunk)

            chunk_id = data["chunk_id"]
            chunk_index = data["chunk_index"]
            metadata = dict(data["metadata"])

            if chunk_id in seen_ids:
                raise ValueError(f"Duplicate chunk ID: {chunk_id}")

            if chunk_index in seen_indexes:
                raise ValueError(f"Duplicate chunk index: {chunk_index}")

            seen_ids.add(chunk_id)
            seen_indexes.add(chunk_index)

            source_pages = (
                chunk.get("source_pages", metadata.get("source_pages", []))
                if isinstance(chunk, dict)
                else metadata.get("source_pages", [])
            )

            token_count = (
                chunk.get("token_count", metadata.get("token_count", 0))
                if isinstance(chunk, dict)
                else metadata.get("token_count", 0)
            )

            if not isinstance(source_pages, list):
                raise ValueError("source_pages must be a list")

            if (
                isinstance(token_count, bool)
                or not isinstance(token_count, int)
                or token_count < 0
            ):
                raise ValueError("token_count must be a non-negative integer")

            strategy = metadata.get(
                "chunking_strategy",
                chunking_strategy,
            )

            if not isinstance(strategy, str) or not strategy.strip():
                raise ValueError("Invalid chunking strategy in metadata")

            metadata["source_pages"] = source_pages
            metadata["token_count"] = token_count
            metadata["chunking_strategy"] = strategy

            validated.append({
                "chunk_id": chunk_id,
                "chunk_index": chunk_index,
                "text": data["text"],
                "source_pages": source_pages,
                "token_count": token_count,
                "chunking_strategy": strategy,
                "metadata": metadata,
            })

        return validated

    def save_chunks(
        self,
        document_id: str,
        tenant_id: str,
        chunks,
        chunking_strategy: str = "recursive",
    ):
        """Insert or update chunks without removing stale chunks."""

        object_id = self._to_object_id(document_id)

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("Tenant ID must be a non-empty string")

        tenant_id = tenant_id.strip()

        validated = self._prepare_chunks(
            chunks,
            chunking_strategy,
        )

        now = datetime.now(timezone.utc)
        operations = []

        for chunk in validated:
            document_data = {
                "chunk_id": chunk["chunk_id"],
                "tenant_id": tenant_id,
                "document_id": object_id,
                "chunk_index": chunk["chunk_index"],
                "text": chunk["text"],
                "token_count": chunk["token_count"],
                "chunking_strategy": chunk["chunking_strategy"],
                "source_pages": chunk["source_pages"],
                "metadata": chunk["metadata"],
                "updated_at": now,
            }

            operations.append(
                UpdateOne(
                    {
                        "tenant_id": tenant_id,
                        "document_id": object_id,
                        "chunk_id": chunk["chunk_id"],
                    },
                    {
                        "$set": document_data,
                        "$setOnInsert": {
                            "created_at": now,
                        },
                    },
                    upsert=True,
                )
            )

        self.collection.bulk_write(operations, ordered=True)

        return self.get_chunks(document_id, tenant_id)

    def replace_chunks(
        self,
        document_id: str,
        tenant_id: str,
        chunks,
        chunking_strategy: str = "recursive",
    ):
        """
        Atomically replace all chunks for one tenant and document.

        Requires MongoDB transaction support.
        """

        object_id = self._to_object_id(document_id)

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("Tenant ID must be a non-empty string")

        tenant_id = tenant_id.strip()

        validated = self._prepare_chunks(
            chunks,
            chunking_strategy,
        )

        now = datetime.now(timezone.utc)

        with self.collection.database.client.start_session() as session:
            with session.start_transaction():
                existing = list(
                    self.collection.find(
                        {
                            "tenant_id": tenant_id,
                            "document_id": object_id,
                        },
                        {
                            "chunk_id": 1,
                            "created_at": 1,
                        },
                        session=session,
                    )
                )

                existing_created_at = {
                    item["chunk_id"]: item.get("created_at", now)
                    for item in existing
                }

                documents = []

                for chunk in validated:
                    documents.append({
                        "tenant_id": tenant_id,
                        "document_id": object_id,
                        "chunk_id": chunk["chunk_id"],
                        "chunk_index": chunk["chunk_index"],
                        "text": chunk["text"],
                        "token_count": chunk["token_count"],
                        "chunking_strategy": chunk["chunking_strategy"],
                        "source_pages": chunk["source_pages"],
                        "metadata": chunk["metadata"],
                        "created_at": existing_created_at.get(
                            chunk["chunk_id"],
                            now,
                        ),
                        "updated_at": now,
                    })

                self.collection.delete_many(
                    {
                        "tenant_id": tenant_id,
                        "document_id": object_id,
                    },
                    session=session,
                )

                self.collection.insert_many(
                    documents,
                    ordered=True,
                    session=session,
                )

        return self.get_chunks(document_id, tenant_id)

    def get_chunks(
        self,
        document_id: str,
        tenant_id: str,
    ):
        """Retrieve all chunks belonging to a tenant's document."""

        object_id = self._to_object_id(document_id)

        cursor = self.collection.find(
            {
                "document_id": object_id,
                "tenant_id": tenant_id,
            }
        ).sort("chunk_index", 1)

        return [
            self._serialize_chunk(chunk)
            for chunk in cursor
        ]

    def get_chunks_by_tenant(
        self,
        tenant_id: str,
        document_id: str = None,
    ):
        """
        Retrieve chunks belonging to one tenant.

        An optional document_id restricts retrieval to one document.
        Tenant isolation is always enforced.
        """

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("Tenant ID must be a non-empty string")

        query = {
            "tenant_id": tenant_id.strip(),
        }

        if document_id is not None:
            object_id = self._to_object_id(document_id)
            query["document_id"] = object_id

        cursor = self.collection.find(query).sort(
            [
                ("document_id", 1),
                ("chunk_index", 1),
            ]
        )

        return [
            self._serialize_chunk(chunk)
            for chunk in cursor
        ]

    def get_chunk(
        self,
        chunk_id: str,
        document_id: str,
        tenant_id: str,
    ):
        """Retrieve one chunk using tenant and document isolation."""

        object_id = self._to_object_id(document_id)

        chunk = self.collection.find_one(
            {
                "chunk_id": chunk_id,
                "document_id": object_id,
                "tenant_id": tenant_id,
            }
        )

        if chunk is None:
            return None

        return self._serialize_chunk(chunk)

    def count_chunks(
        self,
        document_id: str,
        tenant_id: str,
    ) -> int:
        """Count chunks belonging to a tenant's document."""

        object_id = self._to_object_id(document_id)

        return self.collection.count_documents(
            {
                "document_id": object_id,
                "tenant_id": tenant_id,
            }
        )

    def delete_chunks(
        self,
        document_id: str,
        tenant_id: str,
    ) -> int:
        """Delete chunks belonging to one tenant's document."""

        object_id = self._to_object_id(document_id)

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("Tenant ID must be a non-empty string")

        result = self.collection.delete_many(
            {
                "document_id": object_id,
                "tenant_id": tenant_id.strip(),
            }
        )

        return result.deleted_count
