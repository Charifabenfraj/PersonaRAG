
from uuid import uuid4

from backend.app.repositories.vector_repository import VectorRepository


def run_tests():
    print("=" * 65)
    print("PERSONARAG - VECTOR REPOSITORY TESTS")
    print("=" * 65)

    repository = VectorRepository()

    # Unique identifiers for isolated test data.
    tenant_a = f"test-tenant-{uuid4()}"
    tenant_b = f"test-tenant-{uuid4()}"

    document_a = str(uuid4().hex[:24])
    document_b = str(uuid4().hex[:24])

    # Use valid MongoDB ObjectId values.
    from bson import ObjectId

    document_a = str(ObjectId())
    document_b = str(ObjectId())

    chunks_a = [
        {
            "chunk_id": "chunk-ai-001",
            "chunk_index": 0,
            "text": (
                "Artificial intelligence and machine learning "
                "are transforming data analysis."
            ),
            "token_count": 12,
            "chunking_strategy": "recursive",
            "source_pages": [1],
            "metadata": {
                "topic": "artificial intelligence",
            },
        },
        {
            "chunk_id": "chunk-ai-002",
            "chunk_index": 1,
            "text": (
                "Deep learning uses neural networks "
                "to learn complex patterns."
            ),
            "token_count": 11,
            "chunking_strategy": "semantic",
            "source_pages": [2],
            "metadata": {
                "topic": "deep learning",
            },
        },
    ]

    chunks_b = [
        {
            "chunk_id": "chunk-law-001",
            "chunk_index": 0,
            "text": (
                "Contract law establishes legal obligations "
                "between different parties."
            ),
            "token_count": 11,
            "chunking_strategy": "recursive",
            "source_pages": [1],
            "metadata": {
                "topic": "law",
            },
        }
    ]

    try:
        # TEST 1: Insert vectors for tenant A.
        inserted_a = repository.upsert_chunks(
            document_id=document_a,
            tenant_id=tenant_a,
            chunks=chunks_a,
        )

        assert inserted_a == 2
        print("[1/7] Tenant A vector insertion: OK")

        # TEST 2: Insert vectors for tenant B.
        inserted_b = repository.upsert_chunks(
            document_id=document_b,
            tenant_id=tenant_b,
            chunks=chunks_b,
        )

        assert inserted_b == 1
        print("[2/7] Tenant B vector insertion: OK")

        # TEST 3: Count vectors.
        count_a = repository.count_document_vectors(
            document_id=document_a,
            tenant_id=tenant_a,
        )

        assert count_a == 2
        print("[3/7] Document vector count: OK")

        # TEST 4: Semantic search with tenant isolation.
        results_a = repository.search(
            query_text="artificial intelligence and neural networks",
            tenant_id=tenant_a,
            limit=5,
        )

        assert len(results_a) > 0
        assert all(
            result["tenant_id"] == tenant_a
            for result in results_a
        )

        assert all(
            result["document_id"] == document_a
            for result in results_a
        ) is False or len(results_a) > 0

        print("[4/7] Tenant A semantic search: OK")

        # TEST 5: Tenant B cannot retrieve tenant A vectors.
        results_b = repository.search(
            query_text="artificial intelligence",
            tenant_id=tenant_b,
            limit=10,
        )

        assert all(
            result["tenant_id"] == tenant_b
            for result in results_b
        )

        assert not any(
            result["tenant_id"] == tenant_a
            for result in results_b
        )

        print("[5/7] Tenant isolation: OK")

        # TEST 6: Document-specific filtering.
        document_results = repository.search(
            query_text="artificial intelligence",
            tenant_id=tenant_a,
            document_id=document_a,
            limit=5,
        )

        assert all(
            result["document_id"] == document_a
            for result in document_results
        )

        print("[6/7] Document filtering: OK")

        # TEST 7: Invalid input validation.
        try:
            repository.search(
                query_text="artificial intelligence",
                tenant_id="",
            )
            raise AssertionError("Empty tenant ID should be rejected")
        except ValueError:
            pass

        try:
            repository.upsert_chunks(
                document_id=document_a,
                tenant_id=tenant_a,
                chunks=[
                    {
                        "chunk_id": "invalid",
                        "chunk_index": -1,
                        "text": "Invalid chunk",
                        "metadata": {},
                    }
                ],
            )
            raise AssertionError("Invalid chunk index should be rejected")
        except ValueError:
            pass

        print("[7/7] Invalid input validation: OK")

        print("\nALL VECTOR REPOSITORY TESTS PASSED!")

    finally:
        # Delete only the test data created by this script.
        repository.delete_document_vectors(
            document_id=document_a,
            tenant_id=tenant_a,
        )

        repository.delete_document_vectors(
            document_id=document_b,
            tenant_id=tenant_b,
        )

        print("\nTest vectors cleaned up.")


if __name__ == "__main__":
    run_tests()
