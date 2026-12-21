
from unittest.mock import MagicMock

from ai_engine.retrieval.sparse_retrieval import SparseRetrievalService


def create_service(chunks=None):
    """Create a service with a mocked chunk repository."""

    repository = MagicMock()
    repository.get_chunks_by_tenant.return_value = chunks or []

    service = SparseRetrievalService(repository)

    return service, repository


def test_basic_retrieval():
    chunks = [
        {
            "chunk_id": "chunk-001",
            "tenant_id": "tenant-001",
            "text": "Machine learning is a branch of artificial intelligence.",
        },
        {
            "chunk_id": "chunk-002",
            "tenant_id": "tenant-001",
            "text": "Cooking pasta requires boiling water.",
        },
        {
            "chunk_id": "chunk-003",
            "tenant_id": "tenant-001",
            "text": "History and geography are important subjects.",
        },
    ]

    service, repository = create_service(chunks)

    results = service.search(
        query="machine learning",
        tenant_id="tenant-001",
    )

    assert len(results) >= 1
    assert results[0]["chunk_id"] == "chunk-001"
    assert results[0]["score"] > 0

    repository.get_chunks_by_tenant.assert_called_once_with(
        tenant_id="tenant-001",
        document_id=None,
    )


def test_relevance_ranking():
    chunks = [
        {
            "chunk_id": "chunk-001",
            "text": "Artificial intelligence is useful.",
        },
        {
            "chunk_id": "chunk-002",
            "text": "Machine learning machine learning machine learning.",
        },
        {
            "chunk_id": "chunk-003",
            "text": "Cooking and food recipes.",
        },
    ]

    service, _ = create_service(chunks)

    results = service.search(
        query="machine learning",
        tenant_id="tenant-001",
    )

    assert len(results) >= 1
    assert results[0]["chunk_id"] == "chunk-002"


def test_custom_top_k():
    chunks = [
        {
            "chunk_id": "chunk-001",
            "text": "Python programming is useful for machine learning.",
        },
        {
            "chunk_id": "chunk-002",
            "text": "Python programming helps developers.",
        },
        {
            "chunk_id": "chunk-003",
            "text": "Cooking pasta requires boiling water.",
        },
        {
            "chunk_id": "chunk-004",
            "text": "Geography studies countries and continents.",
        },
        {
            "chunk_id": "chunk-005",
            "text": "History explains important historical events.",
        },
    ]

    service, _ = create_service(chunks)

    results = service.search(
        query="python programming",
        tenant_id="tenant-001",
        top_k=2,
    )

    assert len(results) == 2
    assert all(result["score"] > 0 for result in results)


def test_document_filter():
    service, repository = create_service([])

    service.search(
        query="machine learning",
        tenant_id="tenant-001",
        document_id="document-001",
    )

    repository.get_chunks_by_tenant.assert_called_once_with(
        tenant_id="tenant-001",
        document_id="document-001",
    )


def test_tenant_isolation():
    service, repository = create_service([])

    service.search(
        query="machine learning",
        tenant_id="tenant-002",
    )

    args = repository.get_chunks_by_tenant.call_args.kwargs

    assert args["tenant_id"] == "tenant-002"


def test_empty_query():
    service, repository = create_service()

    try:
        service.search("", "tenant-001")
        assert False, "Expected ValueError"
    except ValueError:
        pass

    repository.get_chunks_by_tenant.assert_not_called()


def test_empty_tenant():
    service, repository = create_service()

    try:
        service.search("machine learning", " ")
        assert False, "Expected ValueError"
    except ValueError:
        pass

    repository.get_chunks_by_tenant.assert_not_called()


def test_invalid_top_k():
    service, repository = create_service()

    for value in [0, -1, 1.5, True]:
        try:
            service.search(
                query="machine learning",
                tenant_id="tenant-001",
                top_k=value,
            )
            assert False, f"Expected ValueError for top_k={value}"
        except ValueError:
            pass

    repository.get_chunks_by_tenant.assert_not_called()


def test_empty_repository():
    service, _ = create_service([])

    results = service.search(
        query="machine learning",
        tenant_id="tenant-001",
    )

    assert results == []


def test_query_without_tokens():
    service, repository = create_service()

    results = service.search(
        query="!!! ???",
        tenant_id="tenant-001",
    )

    assert results == []
    repository.get_chunks_by_tenant.assert_not_called()


def test_invalid_repository_result():
    service, repository = create_service()
    repository.get_chunks_by_tenant.return_value = None

    try:
        service.search(
            query="machine learning",
            tenant_id="tenant-001",
        )
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_whitespace_query():
    service, repository = create_service()

    try:
        service.search(
            query="   ",
            tenant_id="tenant-001",
        )
        assert False, "Expected ValueError"
    except ValueError:
        pass

    repository.get_chunks_by_tenant.assert_not_called()


def test_tokenization():
    tokens = SparseRetrievalService.tokenize(
        "Machine Learning Éducation الذكاء الاصطناعي"
    )

    assert "machine" in tokens
    assert "learning" in tokens
    assert "éducation" in tokens
    assert "الذكاء" in tokens


def run_tests():
    tests = [
        test_basic_retrieval,
        test_relevance_ranking,
        test_custom_top_k,
        test_document_filter,
        test_tenant_isolation,
        test_empty_query,
        test_empty_tenant,
        test_invalid_top_k,
        test_empty_repository,
        test_query_without_tokens,
        test_invalid_repository_result,
        test_whitespace_query,
        test_tokenization,
    ]

    passed = 0

    for test in tests:
        try:
            test()
            print(f"[PASS] {test.__name__}")
            passed += 1
        except Exception as error:
            print(f"[FAIL] {test.__name__}: {error}")

    print(f"\n{passed}/{len(tests)} TESTS PASSED")

    if passed != len(tests):
        raise SystemExit(1)


if __name__ == "__main__":
    run_tests()
