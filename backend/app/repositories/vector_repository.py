
import json
import uuid
from datetime import date, datetime
from typing import Any

from bson import ObjectId
from qdrant_client import QdrantClient, models

from ai_engine.embeddings.embedding_model import EmbeddingModel
from backend.app.core.config import settings


class VectorRepository:
    """Repository responsible for tenant-safe vector operations in Qdrant."""

    VECTOR_SIZE = 384

    def __init__(self):
        """Initialize Qdrant client and embedding model."""

        self.collection_name = settings.QDRANT_COLLECTION

        self.client = QdrantClient(
            url=settings.QDRANT_URL,
            api_key=settings.QDRANT_API_KEY,
            timeout=30,
        )

        self.embedding_model = EmbeddingModel()

        self._verify_collection()

    def _verify_collection(self):
        """Verify collection compatibility and create required payload indexes."""

        if not self.client.collection_exists(self.collection_name):
            raise RuntimeError(
                f"Qdrant collection '{self.collection_name}' does not exist"
            )

        info = self.client.get_collection(self.collection_name)
        vectors = info.config.params.vectors

        # PersonaRAG uses one unnamed dense vector per point.
        if isinstance(vectors, dict):
            raise RuntimeError(
                "Named vectors are not supported by this repository"
            )

        if vectors.size != self.VECTOR_SIZE:
            raise RuntimeError(
                f"Expected {self.VECTOR_SIZE} dimensions, "
                f"got {vectors.size}"
            )

        if vectors.distance != models.Distance.COSINE:
            raise RuntimeError(
                "Qdrant collection must use Cosine distance"
            )

        # These indexes are required for tenant-safe filtering.
        for field_name in ("tenant_id", "document_id"):
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field_name,
                field_schema=models.PayloadSchemaType.KEYWORD,
                wait=True,
            )

    @staticmethod
    def _validate_scope(tenant_id: str, document_id: str):
        """Validate tenant and document identifiers."""

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id must be a non-empty string")

        if (
            not isinstance(document_id, str)
            or not ObjectId.is_valid(document_id)
        ):
            raise ValueError(
                "document_id must be a valid MongoDB ObjectId"
            )

        return tenant_id.strip(), str(ObjectId(document_id))

    @staticmethod
    def _point_id(
        tenant_id: str,
        document_id: str,
        chunk_id: str,
    ) -> str:
        """Generate a deterministic UUID for a chunk."""

        identifier = f"{tenant_id}:{document_id}:{chunk_id}"

        return str(
            uuid.uuid5(uuid.NAMESPACE_URL, identifier)
        )

    @classmethod
    def _json_safe(cls, value: Any):
        """Convert values into JSON-compatible payload values."""

        if isinstance(value, ObjectId):
            return str(value)

        if isinstance(value, (datetime, date)):
            return value.isoformat()

        if isinstance(value, dict):
            return {
                str(key): cls._json_safe(item)
                for key, item in value.items()
            }

        if isinstance(value, (list, tuple)):
            return [
                cls._json_safe(item)
                for item in value
            ]

        if hasattr(value, "item"):
            return cls._json_safe(value.item())

        if value is None or isinstance(value, (str, int, float, bool)):
            return value

        return str(value)

    @staticmethod
    def _validate_chunk(chunk: dict) -> dict:
        """Validate and normalize a chunk received from MongoDB."""

        if not isinstance(chunk, dict):
            raise ValueError("Each chunk must be a dictionary")

        chunk_id = chunk.get("chunk_id")
        text = chunk.get("text")

        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError("chunk_id must be a non-empty string")

        if not isinstance(text, str) or not text.strip():
            raise ValueError("Chunk text must be a non-empty string")

        chunk_index = chunk.get(
            "chunk_index",
            chunk.get("index"),
        )

        if (
            isinstance(chunk_index, bool)
            or not isinstance(chunk_index, int)
            or chunk_index < 0
        ):
            raise ValueError(
                "chunk_index must be a non-negative integer"
            )

        metadata = chunk.get("metadata", {})

        if metadata is None:
            metadata = {}

        if not isinstance(metadata, dict):
            raise ValueError("Chunk metadata must be a dictionary")

        source_pages = chunk.get(
            "source_pages",
            metadata.get("source_pages", []),
        )

        if source_pages is None:
            source_pages = []

        if not isinstance(source_pages, list):
            raise ValueError("source_pages must be a list")

        token_count = chunk.get("token_count", 0)

        if (
            isinstance(token_count, bool)
            or not isinstance(token_count, int)
            or token_count < 0
        ):
            raise ValueError(
                "token_count must be a non-negative integer"
            )

        return {
            "chunk_id": chunk_id.strip(),
            "chunk_index": chunk_index,
            "text": text.strip(),
            "metadata": metadata,
            "source_pages": source_pages,
            "token_count": token_count,
            "strategy": chunk.get(
                "chunking_strategy",
                chunk.get("strategy", "recursive"),
            ),
        }

    def upsert_chunks(
        self,
        document_id: str,
        tenant_id: str,
        chunks: list[dict],
        chunking_strategy: str = "recursive",
    ) -> int:
        """Generate embeddings and insert or update document chunks."""

        tenant_id, document_id = self._validate_scope(
            tenant_id,
            document_id,
        )

        if not isinstance(chunks, list):
            raise ValueError("chunks must be a list")

        if not chunks:
            return 0

        validated_chunks = [
            self._validate_chunk(chunk)
            for chunk in chunks
        ]

        chunk_ids = [
            chunk["chunk_id"]
            for chunk in validated_chunks
        ]

        if len(chunk_ids) != len(set(chunk_ids)):
            raise ValueError(
                "Duplicate chunk_id values are not allowed"
            )

        texts = [
            chunk["text"]
            for chunk in validated_chunks
        ]

        embeddings = self.embedding_model.encode_batch(texts)

        if len(embeddings) != len(validated_chunks):
            raise RuntimeError(
                "Embedding count does not match chunk count"
            )

        points = []

        for chunk, embedding in zip(validated_chunks, embeddings):

            if len(embedding) != self.VECTOR_SIZE:
                raise ValueError(
                    f"Expected embedding dimension {self.VECTOR_SIZE}, "
                    f"got {len(embedding)}"
                )

            payload = {
                "tenant_id": tenant_id,
                "document_id": document_id,
                "chunk_id": chunk["chunk_id"],
                "chunk_index": chunk["chunk_index"],
                "text": chunk["text"],
                "token_count": chunk["token_count"],
                "chunking_strategy": (
                    chunk["strategy"] or chunking_strategy
                ),
                "source_pages": chunk["source_pages"],
                "metadata": self._json_safe(chunk["metadata"]),
            }

            points.append(
                models.PointStruct(
                    id=self._point_id(
                        tenant_id,
                        document_id,
                        chunk["chunk_id"],
                    ),
                    vector=embedding,
                    payload=payload,
                )
            )

        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True,
        )

        return len(points)

    def search(
        self,
        query_text: str,
        tenant_id: str,
        limit: int = 5,
        document_id: str | None = None,
        score_threshold: float | None = None,
    ) -> list[dict]:
        """Search vectors while strictly enforcing tenant isolation."""

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id must be a non-empty string")

        if not isinstance(query_text, str) or not query_text.strip():
            raise ValueError("query_text must be a non-empty string")

        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or limit <= 0
        ):
            raise ValueError("limit must be a positive integer")

        tenant_id = tenant_id.strip()

        conditions = [
            models.FieldCondition(
                key="tenant_id",
                match=models.MatchValue(value=tenant_id),
            )
        ]

        if document_id is not None:
            if not ObjectId.is_valid(document_id):
                raise ValueError(
                    "document_id must be a valid MongoDB ObjectId"
                )

            conditions.append(
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchValue(
                        value=str(ObjectId(document_id))
                    ),
                )
            )

        query_vector = self.embedding_model.encode(
            query_text.strip()
        )

        if len(query_vector) != self.VECTOR_SIZE:
            raise ValueError(
                f"Expected query embedding dimension {self.VECTOR_SIZE}, "
                f"got {len(query_vector)}"
            )

        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=models.Filter(
                must=conditions
            ),
            limit=limit,
            score_threshold=score_threshold,
            with_payload=True,
        )

        results = []

        for point in response.points:
            payload = point.payload or {}

            results.append({
                "id": str(point.id),
                "score": point.score,
                **payload,
            })

        return results

    def delete_document_vectors(
        self,
        document_id: str,
        tenant_id: str,
    ) -> bool:
        """Delete vectors belonging to one document and one tenant."""

        tenant_id, document_id = self._validate_scope(
            tenant_id,
            document_id,
        )

        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="tenant_id",
                            match=models.MatchValue(value=tenant_id),
                        ),
                        models.FieldCondition(
                            key="document_id",
                            match=models.MatchValue(value=document_id),
                        ),
                    ]
                )
            ),
            wait=True,
        )

        return True

    def count_document_vectors(
        self,
        document_id: str,
        tenant_id: str,
    ) -> int:
        """Count vectors belonging to one document and one tenant."""

        tenant_id, document_id = self._validate_scope(
            tenant_id,
            document_id,
        )

        result = self.client.count(
            collection_name=self.collection_name,
            count_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="tenant_id",
                        match=models.MatchValue(value=tenant_id),
                    ),
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=document_id),
                    ),
                ]
            ),
            exact=True,
        )

        return result.count

    # ==========================================================
    # REINDEXING SUPPORT
    # ==========================================================

    def get_document_vector_ids(
        self,
        document_id: str,
        tenant_id: str,
    ) -> list[str]:
        """Retrieve all Qdrant point IDs for one tenant and document."""

        tenant_id, document_id = self._validate_scope(
            tenant_id,
            document_id,
        )

        document_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="tenant_id",
                    match=models.MatchValue(value=tenant_id),
                ),
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchValue(value=document_id),
                ),
            ]
        )

        point_ids = []
        offset = None

        while True:
            points, next_offset = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=document_filter,
                limit=256,
                offset=offset,
                with_payload=False,
                with_vectors=False,
            )

            point_ids.extend(
                str(point.id)
                for point in points
            )

            if next_offset is None:
                break

            offset = next_offset

        return point_ids

    def delete_document_vectors_except(
        self,
        document_id: str,
        tenant_id: str,
        keep_chunk_ids: list[str],
    ) -> int:
        """
        Delete obsolete vectors while preserving specified chunks.

        Only vectors belonging to the given tenant and document
        are affected.
        """

        tenant_id, document_id = self._validate_scope(
            tenant_id,
            document_id,
        )

        if not isinstance(keep_chunk_ids, list):
            raise ValueError("keep_chunk_ids must be a list")

        if any(
            not isinstance(chunk_id, str) or not chunk_id.strip()
            for chunk_id in keep_chunk_ids
        ):
            raise ValueError(
                "Every chunk ID must be a non-empty string"
            )

        if len(keep_chunk_ids) != len(set(keep_chunk_ids)):
            raise ValueError(
                "Duplicate chunk IDs are not allowed"
            )

        keep_point_ids = {
            self._point_id(
                tenant_id,
                document_id,
                chunk_id,
            )
            for chunk_id in keep_chunk_ids
        }

        existing_point_ids = self.get_document_vector_ids(
            document_id,
            tenant_id,
        )

        obsolete_ids = [
            point_id
            for point_id in existing_point_ids
            if point_id not in keep_point_ids
        ]

        if not obsolete_ids:
            return 0

        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.PointIdsList(
                points=obsolete_ids,
            ),
            wait=True,
        )

        return len(obsolete_ids)
