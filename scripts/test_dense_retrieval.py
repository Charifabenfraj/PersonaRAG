
from unittest.mock import Mock

from ai_engine.retrieval.dense_retrieval import (
    DenseRetrievalService,
)


def create_service():
    """Create a service with a mocked vector repository."""

    repository = Mock()

    repository.search.return_value = [
        {
            "chunk_id": "chunk-001",
            "text": "Machine Learning is a subset of AI.",
            "score": 0.92,
            "tenant_id": "tenant-001",
            "document_id": "507f1f77bcf86cd799439011",
        },
        {
            "chunk_id": "chunk-002",
            "text": "Machine Learning uses data to learn patterns.",
            "score": 0.85,
            "tenant_id": "tenant-001",
            "document_id": "507f1f77bcf86cd799439011",
        },
    ]

    service = DenseRetrievalService(
        vector_repository=repository
    )

    return service, repository


def test_basic_retrieval():
    service, repository = create_service()

    results = service.retrieve(
        query="What is Machine Learning?",
        tenant_id="tenant-001",
    )

    assert len(results) == 2
    assert results[0]["score"] == 0.92
    assert results[0]["chunk_id"] == "chunk-001"

    repository.search.assert_called_once_with(
        query_text="What is Machine Learning?",
        tenant_id="tenant-001",
        limit=5,
        document_id=None,
        score_threshold=None,
    )


def test_custom_top_k():
    service, repository = create_service()

    service.retrieve(
        query="Explain AI",
        tenant_id="tenant-001",
        top_k=10,
    )

    assert repository.search.call_args.kwargs["limit"] == 10


def test_document_filter():
    service, repository = create_service()

    document_id = "507f1f77bcf86cd799439011"

    service.retrieve(
        query="Explain AI",
        tenant_id="tenant-001",
        document_id=document_id,
    )

    assert (
        repository.search.call_args.kwargs["document_id"]
        == document_id
    )


def test_score_threshold():
    service, repository = create_service()

    service.retrieve(
        query="Explain AI",
        tenant_id="tenant-001",
        score_threshold=0.75,
    )

    assert (
        repository.search.call_args.kwargs["score_threshold"]
        == 0.75
    )


def test_tenant_isolation():
    service, repository = create_service()

    service.retrieve(
        query="Explain AI",
        tenant_id="tenant-002",
    )

    assert (
        repository.search.call_args.kwargs["tenant_id"]
        == "tenant-002"
    )


def test_query_whitespace():
    service, repository = create_service()

    service.retrieve(
        query="  Explain AI  ",
        tenant_id=" tenant-001 ",
    )

    call_args = repository.search.call_args.kwargs

    assert call_args["query_text"] == "Explain AI"
    assert call_args["tenant_id"] == "tenant-001"


def test_empty_query():
    service, repository = create_service()

    try:
        service.retrieve(
            query="   ",
            tenant_id="tenant-001",
        )
        assert False, "Expected ValueError"
    except ValueError:
        pass

    repository.search.assert_not_called()


def test_empty_tenant():
    service, repository = create_service()

    try:
        service.retrieve(
            query="Explain AI",
            tenant_id=" ",
        )
        assert False, "Expected ValueError"
    except ValueError:
        pass

    repository.search.assert_not_called()


def test_invalid_top_k():
    service, repository = create_service()

    for invalid_value in [0, -1, 1.5, True, "5"]:
        try:
            service.retrieve(
                query="Explain AI",
                tenant_id="tenant-001",
                top_k=invalid_value,
            )
            assert False, f"Expected ValueError for {invalid_value}"
        except ValueError:
            pass

    repository.search.assert_not_called()


def test_invalid_score_threshold():
    service, repository = create_service()

    for invalid_value in [-0.1, 1.1, True, "0.5"]:
        try:
            service.retrieve(
                query="Explain AI",
                tenant_id="tenant-001",
                score_threshold=invalid_value,
            )
            assert False, (
                f"Expected ValueError for {invalid_value}"
            )
        except ValueError:
            pass

    repository.search.assert_not_called()


def test_repository_result_validation():
    service, repository = create_service()

    repository.search.return_value = None

    try:
        service.retrieve(
            query="Explain AI",
            tenant_id="tenant-001",
        )
        assert False, "Expected RuntimeError"
    except RuntimeError:
        pass


def run_tests():
    tests = [
        test_basic_retrieval,
        test_custom_top_k,
        test_document_filter,
        test_score_threshold,
        test_tenant_isolation,
        test_query_whitespace,
        test_empty_query,
        test_empty_tenant,
        test_invalid_top_k,
        test_invalid_score_threshold,
        test_repository_result_validation,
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
