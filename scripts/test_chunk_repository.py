
from uuid import uuid4

from bson import ObjectId

from backend.app.core.database import get_database
from backend.app.repositories.chunk_repository import ChunkRepository


def main():
    print("=" * 65)
    print("PERSONARAG - CHUNK REPOSITORY TEST")
    print("=" * 65)

    repository = ChunkRepository()
    collection = get_database()["chunks"]

    tenant_a = f"test_tenant_{uuid4().hex}"
    tenant_b = f"test_tenant_{uuid4().hex}"

    document_id = str(ObjectId())

    chunks = [
        {
            "chunk_id": "chunk_test_001",
            "index": 0,
            "text": "PersonaRAG is a personalized RAG platform.",
            "metadata": {
                "token_count": 10,
                "source_pages": [1],
                "chunking_strategy": "recursive",
            },
        },
        {
            "chunk_id": "chunk_test_002",
            "index": 1,
            "text": "It uses artificial intelligence for document retrieval.",
            "metadata": {
                "token_count": 12,
                "source_pages": [1, 2],
                "chunking_strategy": "recursive",
            },
        },
        {
            "chunk_id": "chunk_test_003",
            "index": 2,
            "text": "It provides personalized answers.",
            "metadata": {
                "token_count": 7,
                "source_pages": [2],
                "chunking_strategy": "recursive",
            },
        },
    ]

    try:
        print("\n[1/8] Testing chunk creation...")

        saved_chunks = repository.save_chunks(
            document_id=document_id,
            tenant_id=tenant_a,
            chunks=chunks,
            chunking_strategy="recursive",
        )

        assert len(saved_chunks) == 3
        assert saved_chunks[0]["tenant_id"] == tenant_a
        assert saved_chunks[0]["document_id"] == document_id
        assert saved_chunks[0]["chunk_id"] == "chunk_test_001"
        assert saved_chunks[0]["token_count"] == 10

        print("SUCCESS: Three chunks created!")

        print("\n[2/8] Testing chunk retrieval and ordering...")

        retrieved = repository.get_chunks(
            document_id=document_id,
            tenant_id=tenant_a,
        )

        assert len(retrieved) == 3

        indexes = [chunk["chunk_index"] for chunk in retrieved]

        assert indexes == [0, 1, 2]

        assert retrieved[0]["text"] == (
            "PersonaRAG is a personalized RAG platform."
        )

        print("SUCCESS: Chunks retrieved in the correct order!")

        print("\n[3/8] Testing chunk count...")

        count = repository.count_chunks(
            document_id=document_id,
            tenant_id=tenant_a,
        )

        assert count == 3

        print("SUCCESS: Chunk count is correct!")

        print("\n[4/8] Testing chunk update without duplicates...")

        updated_chunks = [
            {
                "chunk_id": "chunk_test_001",
                "index": 0,
                "text": "Updated PersonaRAG introduction.",
                "metadata": {
                    "token_count": 5,
                    "source_pages": [1],
                    "chunking_strategy": "semantic",
                },
            },
            chunks[1],
            chunks[2],
        ]

        updated = repository.save_chunks(
            document_id=document_id,
            tenant_id=tenant_a,
            chunks=updated_chunks,
            chunking_strategy="recursive",
        )

        assert len(updated) == 3
        assert updated[0]["text"] == "Updated PersonaRAG introduction."
        assert updated[0]["token_count"] == 5
        assert updated[0]["chunking_strategy"] == "semantic"

        count = collection.count_documents({
            "document_id": ObjectId(document_id),
            "tenant_id": tenant_a,
        })

        assert count == 3

        print("SUCCESS: Chunks updated without duplicates!")

        print("\n[5/8] Testing single chunk retrieval...")

        single_chunk = repository.get_chunk(
            chunk_id="chunk_test_002",
            document_id=document_id,
            tenant_id=tenant_a,
        )

        assert single_chunk is not None
        assert single_chunk["chunk_index"] == 1
        assert single_chunk["text"] == chunks[1]["text"]

        missing_chunk = repository.get_chunk(
            chunk_id="unknown_chunk",
            document_id=document_id,
            tenant_id=tenant_a,
        )

        assert missing_chunk is None

        print("SUCCESS: Single chunk retrieval works!")

        print("\n[6/8] Testing tenant isolation...")

        other_tenant_chunks = repository.get_chunks(
            document_id=document_id,
            tenant_id=tenant_b,
        )

        assert other_tenant_chunks == []

        other_tenant_chunk = repository.get_chunk(
            chunk_id="chunk_test_001",
            document_id=document_id,
            tenant_id=tenant_b,
        )

        assert other_tenant_chunk is None

        other_tenant_count = repository.count_chunks(
            document_id=document_id,
            tenant_id=tenant_b,
        )

        assert other_tenant_count == 0

        print("SUCCESS: Tenant isolation is respected!")

        print("\n[7/8] Testing invalid chunk validation...")

        invalid_chunks = [
            {
                "chunk_id": "",
                "index": 0,
                "text": "Invalid chunk",
                "metadata": {},
            },
            {
                "chunk_id": "invalid_index",
                "index": -1,
                "text": "Invalid chunk",
                "metadata": {},
            },
            {
                "chunk_id": "invalid_text",
                "index": 0,
                "text": "   ",
                "metadata": {},
            },
            {
                "chunk_id": "invalid_metadata",
                "index": 0,
                "text": "Valid text",
                "metadata": "invalid",
            },
            {
                "chunk_id": "invalid_tokens",
                "index": 0,
                "text": "Valid text",
                "metadata": {
                    "token_count": -1,
                },
            },
        ]

        for invalid_chunk in invalid_chunks:
            try:
                repository.save_chunks(
                    document_id=document_id,
                    tenant_id=tenant_a,
                    chunks=[invalid_chunk],
                )
                raise AssertionError(
                    "Invalid chunk was unexpectedly accepted."
                )
            except ValueError:
                pass

        # Duplicate chunk IDs must also be rejected.
        duplicate_chunks = [
            {
                "chunk_id": "duplicate",
                "index": 0,
                "text": "First chunk",
                "metadata": {},
            },
            {
                "chunk_id": "duplicate",
                "index": 1,
                "text": "Second chunk",
                "metadata": {},
            },
        ]

        try:
            repository.save_chunks(
                document_id=document_id,
                tenant_id=tenant_a,
                chunks=duplicate_chunks,
            )
            raise AssertionError("Duplicate chunk IDs were accepted.")
        except ValueError:
            pass

        # Invalid document IDs must be rejected.
        try:
            repository.get_chunks(
                document_id="invalid_id",
                tenant_id=tenant_a,
            )
            raise AssertionError("Invalid document ID was accepted.")
        except ValueError:
            pass

        print("SUCCESS: Invalid data is rejected!")

        print("\n[8/8] Testing tenant-safe deletion...")

        deleted_by_other_tenant = repository.delete_chunks(
            document_id=document_id,
            tenant_id=tenant_b,
        )

        assert deleted_by_other_tenant == 0

        assert repository.count_chunks(
            document_id=document_id,
            tenant_id=tenant_a,
        ) == 3

        deleted = repository.delete_chunks(
            document_id=document_id,
            tenant_id=tenant_a,
        )

        assert deleted == 3

        assert repository.get_chunks(
            document_id=document_id,
            tenant_id=tenant_a,
        ) == []

        print("SUCCESS: Tenant-safe deletion works!")

        print("\n" + "=" * 65)
        print("ALL CHUNK REPOSITORY TESTS PASSED!")
        print("=" * 65)

    finally:
        collection.delete_many({
            "document_id": ObjectId(document_id),
            "tenant_id": tenant_a,
        })


if __name__ == "__main__":
    main()
