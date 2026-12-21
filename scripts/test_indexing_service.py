
from unittest.mock import MagicMock

from backend.app.services.indexing_service import IndexingService


DOCUMENT_ID = "507f1f77bcf86cd799439011"
TENANT_ID = "tenant_test_001"


class FakeChunk:
    def __init__(self, chunk_id, index, text, metadata):
        self.chunk_id = chunk_id
        self.index = index
        self.text = text
        self.metadata = metadata


class FakeChunker:
    def __init__(self, chunks=None):
        self.chunks = chunks or []
        self.received_pages = None
        self.received_metadata = None

    def chunk_pages(
        self,
        pages,
        document_id,
        tenant_id,
        document_metadata=None,
    ):
        self.received_pages = pages
        self.received_metadata = document_metadata

        return self.chunks

    @staticmethod
    def _token_count(text):
        return len(text.split())


def build_service(
    content=None,
    chunks=None,
    strategy="recursive",
):
    content_repository = MagicMock()
    chunk_repository = MagicMock()
    vector_repository = MagicMock()

    content_repository.get_content.return_value = content

    chunk_repository.get_chunks.return_value = []
    vector_repository.count_document_vectors.return_value = 0
    vector_repository.upsert_chunks.return_value = len(chunks or [])

    fake_chunker = FakeChunker(chunks)

    service = IndexingService(
        content_repository=content_repository,
        chunk_repository=chunk_repository,
        vector_repository=vector_repository,
        recursive_chunker=fake_chunker,
        semantic_chunker=fake_chunker,
    )

    return (
        service,
        content_repository,
        chunk_repository,
        vector_repository,
        fake_chunker,
    )


def test_recursive_indexing_success():
    content = {
        "cleaned_pages": [
            {"number": 1, "text": "Introduction to artificial intelligence"},
            {"number": 2, "text": "Machine learning fundamentals"},
        ],
        "metadata": {"filename": "course.pdf"},
    }

    chunks = [
        FakeChunk(
            "temporary-1",
            0,
            "Introduction to artificial intelligence",
            {
                "source_pages": [1],
                "start_page": 1,
                "end_page": 1,
            },
        ),
        FakeChunk(
            "temporary-2",
            1,
            "Machine learning fundamentals",
            {
                "source_pages": [2],
                "start_page": 2,
                "end_page": 2,
            },
        ),
    ]

    (
        service,
        content_repo,
        chunk_repo,
        vector_repo,
        chunker,
    ) = build_service(content, chunks)

    result = service.index_document(
        DOCUMENT_ID,
        TENANT_ID,
        strategy="recursive",
    )

    assert result["status"] == "indexed"
    assert result["chunk_count"] == 2
    assert result["vector_count"] == 2

    assert chunker.received_pages == content["cleaned_pages"]
    assert chunker.received_metadata == content["metadata"]

    chunk_repo.save_chunks.assert_called_once()
    vector_repo.upsert_chunks.assert_called_once()

    saved_chunks = chunk_repo.save_chunks.call_args.kwargs["chunks"]

    assert saved_chunks[0]["source_pages"] == [1]
    assert saved_chunks[1]["source_pages"] == [2]

    assert saved_chunks[0]["chunk_id"] != "temporary-1"

    content_repo.get_content.assert_called_once_with(
        DOCUMENT_ID,
        TENANT_ID,
    )


def test_semantic_strategy_selection():
    content = {
        "cleaned_text": "Semantic indexing test content.",
        "metadata": {},
    }

    chunks = [
        FakeChunk(
            "temporary-1",
            0,
            "Semantic indexing test content.",
            {"source_pages": [1]},
        )
    ]

    (
        service,
        _,
        chunk_repo,
        vector_repo,
        chunker,
    ) = build_service(content, chunks)

    result = service.index_document(
        DOCUMENT_ID,
        TENANT_ID,
        strategy="semantic",
    )

    assert result["strategy"] == "semantic"
    assert result["status"] == "indexed"

    chunk_repo.save_chunks.assert_called_once()
    vector_repo.upsert_chunks.assert_called_once()


def test_missing_document_content():
    (
        service,
        content_repo,
        chunk_repo,
        vector_repo,
        _,
    ) = build_service(content=None)

    try:
        service.index_document(DOCUMENT_ID, TENANT_ID)
        assert False, "Expected ValueError"
    except ValueError as error:
        assert "not found" in str(error)

    content_repo.get_content.assert_called_once()
    chunk_repo.save_chunks.assert_not_called()
    vector_repo.upsert_chunks.assert_not_called()


def test_invalid_strategy():
    (
        service,
        content_repo,
        chunk_repo,
        vector_repo,
        _,
    ) = build_service()

    try:
        service.index_document(
            DOCUMENT_ID,
            TENANT_ID,
            strategy="invalid",
        )
        assert False, "Expected ValueError"
    except ValueError as error:
        assert "strategy" in str(error)

    content_repo.get_content.assert_not_called()
    chunk_repo.save_chunks.assert_not_called()
    vector_repo.upsert_chunks.assert_not_called()


def test_empty_chunking_result():
    content = {
        "cleaned_text": "Some document content.",
        "metadata": {},
    }

    (
        service,
        _,
        chunk_repo,
        vector_repo,
        _,
    ) = build_service(content, chunks=[])

    try:
        service.index_document(DOCUMENT_ID, TENANT_ID)
        assert False, "Expected ValueError"
    except ValueError as error:
        assert "no usable chunks" in str(error)

    chunk_repo.save_chunks.assert_not_called()
    vector_repo.upsert_chunks.assert_not_called()


def test_identical_index_is_idempotent():
    content = {
        "cleaned_text": "Stable content for retry.",
        "metadata": {},
    }

    chunks = [
        FakeChunk(
            "temporary-id",
            0,
            "Stable content for retry.",
            {"source_pages": [1]},
        )
    ]

    (
        service,
        _,
        chunk_repo,
        vector_repo,
        _,
    ) = build_service(content, chunks)

    records = service._build_chunk_records(
        chunks=chunks,
        chunker=service.recursive_chunker,
        tenant_id=TENANT_ID,
        document_id=DOCUMENT_ID,
        strategy="recursive",
    )

    chunk_repo.get_chunks.return_value = [
        {
            "chunk_id": records[0]["chunk_id"],
            "chunk_index": 0,
            "text": records[0]["text"],
            "chunking_strategy": "recursive",
        }
    ]

    vector_repo.count_document_vectors.return_value = 1

    result = service.index_document(
        DOCUMENT_ID,
        TENANT_ID,
        strategy="recursive",
    )

    assert result["status"] == "already_indexed"
    assert result["chunk_count"] == 1

    chunk_repo.save_chunks.assert_not_called()
    vector_repo.upsert_chunks.assert_not_called()


def test_qdrant_failure_triggers_compensation():
    content = {
        "cleaned_text": "Test compensation.",
        "metadata": {},
    }

    chunks = [
        FakeChunk(
            "temporary-id",
            0,
            "Test compensation.",
            {"source_pages": [1]},
        )
    ]

    (
        service,
        _,
        chunk_repo,
        vector_repo,
        _,
    ) = build_service(content, chunks)

    vector_repo.upsert_chunks.side_effect = RuntimeError(
        "Simulated Qdrant failure"
    )

    try:
        service.index_document(DOCUMENT_ID, TENANT_ID)
        assert False, "Expected RuntimeError"
    except RuntimeError as error:
        assert "Qdrant failure" in str(error)

    chunk_repo.save_chunks.assert_called_once()

    vector_repo.delete_document_vectors.assert_called_once_with(
        DOCUMENT_ID,
        TENANT_ID,
    )

    chunk_repo.delete_chunks.assert_called_once_with(
        DOCUMENT_ID,
        TENANT_ID,
    )


def test_tenant_isolation_in_content_lookup():
    content = {
        "cleaned_text": "Tenant isolation test.",
        "metadata": {},
    }

    chunks = [
        FakeChunk(
            "temporary-id",
            0,
            "Tenant isolation test.",
            {"source_pages": [1]},
        )
    ]

    (
        service,
        content_repo,
        _,
        _,
        _,
    ) = build_service(content, chunks)

    service.index_document(
        DOCUMENT_ID,
        "tenant_other_002",
    )

    content_repo.get_content.assert_called_once_with(
        DOCUMENT_ID,
        "tenant_other_002",
    )


def run_tests():
    tests = [
        test_recursive_indexing_success,
        test_semantic_strategy_selection,
        test_missing_document_content,
        test_invalid_strategy,
        test_empty_chunking_result,
        test_identical_index_is_idempotent,
        test_qdrant_failure_triggers_compensation,
        test_tenant_isolation_in_content_lookup,
    ]

    print("=" * 65)
    print("PERSONARAG - INDEXING SERVICE TESTS")
    print("=" * 65)

    passed = 0

    for test in tests:
        try:
            test()
            passed += 1
            print(f"[PASS] {test.__name__}")
        except Exception as error:
            print(f"[FAIL] {test.__name__}: {error}")
            raise

    print("=" * 65)
    print(f"RESULT: {passed}/{len(tests)} TESTS PASSED")
    print("=" * 65)


if __name__ == "__main__":
    run_tests()
