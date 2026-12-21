
from unittest.mock import MagicMock

from ai_engine.retrieval.hybrid_retrieval import HybridRetrievalService


def create_service(dense_results=None, sparse_results=None, rrf_k=60):
    """Create a hybrid service with mocked retrieval engines."""

    dense = MagicMock()
    sparse = MagicMock()

    dense.search.return_value = dense_results or []
    sparse.search.return_value = sparse_results or []

    service = HybridRetrievalService(
        dense_retrieval=dense,
        sparse_retrieval=sparse,
        rrf_k=rrf_k,
    )

    return service, dense, sparse


def test_basic_hybrid_retrieval():
    dense_results = [
        {"chunk_id": "chunk-001", "text": "Machine learning"},
        {"chunk_id": "chunk-002", "text": "Artificial intelligence"},
    ]

    sparse_results = [
        {"chunk_id": "chunk-002", "text": "Artificial intelligence"},
        {"chunk_id": "chunk-003", "text": "Deep learning"},
    ]

    service, _, _ = create_service(dense_results, sparse_results)

    results = service.search(
        query="machine learning",
        tenant_id="tenant-001",
    )

    assert len(results) == 3
    assert results[0]["chunk_id"] == "chunk-002"


def test_rrf_score_calculation():
    service, _, _ = create_service(rrf_k=60)

    dense_results = [
        {"chunk_id": "chunk-001", "text": "Content A"},
        {"chunk_id": "chunk-002", "text": "Content B"},
    ]

    sparse_results = [
        {"chunk_id": "chunk-002", "text": "Content B"},
        {"chunk_id": "chunk-001", "text": "Content A"},
    ]

    results = service.reciprocal_rank_fusion(
        dense_results,
        sparse_results,
    )

    scores = {
        item["chunk_id"]: item["rrf_score"]
        for item in results
    }

    expected_chunk_001 = (1 / 61) + (1 / 62)
    expected_chunk_002 = (1 / 62) + (1 / 61)

    assert abs(scores["chunk-001"] - expected_chunk_001) < 1e-10
    assert abs(scores["chunk-002"] - expected_chunk_002) < 1e-10


def test_chunk_present_in_both_engines():
    dense_results = [
        {"chunk_id": "chunk-001", "text": "Machine learning"},
    ]

    sparse_results = [
        {"chunk_id": "chunk-001", "text": "Machine learning"},
    ]

    service, _, _ = create_service(dense_results, sparse_results)

    results = service.reciprocal_rank_fusion(
        dense_results,
        sparse_results,
    )

    assert len(results) == 1
    assert results[0]["sources"] == ["dense", "sparse"]


def test_relevance_ranking():
    dense_results = [
        {"chunk_id": "chunk-001", "text": "Content A"},
        {"chunk_id": "chunk-002", "text": "Content B"},
    ]

    sparse_results = [
        {"chunk_id": "chunk-002", "text": "Content B"},
        {"chunk_id": "chunk-001", "text": "Content A"},
    ]

    service, _, _ = create_service(dense_results, sparse_results)

    results = service.reciprocal_rank_fusion(
        dense_results,
        sparse_results,
    )

    assert results[0]["chunk_id"] == "chunk-001"
    assert results[1]["chunk_id"] == "chunk-002"


def test_custom_top_k():
    dense_results = [
        {"chunk_id": f"chunk-{i}", "text": f"Content {i}"}
        for i in range(5)
    ]

    sparse_results = [
        {"chunk_id": f"chunk-{i}", "text": f"Content {i}"}
        for i in range(5, 10)
    ]

    service, _, _ = create_service(dense_results, sparse_results)

    results = service.search(
        query="test query",
        tenant_id="tenant-001",
        top_k=3,
    )

    assert len(results) == 3


def test_dense_and_sparse_top_k():
    service, dense, sparse = create_service()

    service.search(
        query="machine learning",
        tenant_id="tenant-001",
        top_k=5,
        dense_top_k=10,
        sparse_top_k=8,
    )

    dense.search.assert_called_once_with(
        query="machine learning",
        tenant_id="tenant-001",
        top_k=10,
        document_id=None,
    )

    sparse.search.assert_called_once_with(
        query="machine learning",
        tenant_id="tenant-001",
        top_k=8,
        document_id=None,
    )


def test_tenant_isolation():
    service, dense, sparse = create_service()

    service.search(
        query="machine learning",
        tenant_id="tenant-002",
    )

    assert dense.search.call_args.kwargs["tenant_id"] == "tenant-002"
    assert sparse.search.call_args.kwargs["tenant_id"] == "tenant-002"


def test_document_filter():
    service, dense, sparse = create_service()

    service.search(
        query="machine learning",
        tenant_id="tenant-001",
        document_id="document-001",
    )

    assert dense.search.call_args.kwargs["document_id"] == "document-001"
    assert sparse.search.call_args.kwargs["document_id"] == "document-001"


def test_empty_query():
    service, dense, sparse = create_service()

    try:
        service.search("", "tenant-001")
        assert False, "Expected ValueError"
    except ValueError:
        pass

    dense.search.assert_not_called()
    sparse.search.assert_not_called()


def test_empty_tenant():
    service, dense, sparse = create_service()

    try:
        service.search("machine learning", " ")
        assert False, "Expected ValueError"
    except ValueError:
        pass

    dense.search.assert_not_called()
    sparse.search.assert_not_called()


def test_invalid_top_k():
    service, dense, sparse = create_service()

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

    dense.search.assert_not_called()
    sparse.search.assert_not_called()


def test_invalid_rrf_k():
    for value in [0, -1, 1.5, True]:
        try:
            HybridRetrievalService(
                dense_retrieval=MagicMock(),
                sparse_retrieval=MagicMock(),
                rrf_k=value,
            )
            assert False, f"Expected ValueError for rrf_k={value}"
        except ValueError:
            pass


def test_invalid_dense_top_k():
    service, dense, sparse = create_service()

    for value in [0, -1, 1.5, True]:
        try:
            service.search(
                query="machine learning",
                tenant_id="tenant-001",
                dense_top_k=value,
            )
            assert False, f"Expected ValueError for dense_top_k={value}"
        except ValueError:
            pass

    dense.search.assert_not_called()
    sparse.search.assert_not_called()


def test_invalid_sparse_top_k():
    service, dense, sparse = create_service()

    for value in [0, -1, 1.5, True]:
        try:
            service.search(
                query="machine learning",
                tenant_id="tenant-001",
                sparse_top_k=value,
            )
            assert False, f"Expected ValueError for sparse_top_k={value}"
        except ValueError:
            pass

    dense.search.assert_not_called()
    sparse.search.assert_not_called()


def test_empty_results():
    service, _, _ = create_service([], [])

    results = service.search(
        query="machine learning",
        tenant_id="tenant-001",
    )

    assert results == []


def test_duplicate_chunks_in_same_source():
    dense_results = [
        {"chunk_id": "chunk-001", "text": "Content A"},
        {"chunk_id": "chunk-001", "text": "Content A duplicate"},
    ]

    service, _, _ = create_service()

    results = service.reciprocal_rank_fusion(
        dense_results,
        [],
    )

    assert len(results) == 1
    assert results[0]["chunk_id"] == "chunk-001"


def test_missing_chunk_id():
    service, _, _ = create_service()

    try:
        service.reciprocal_rank_fusion(
            [{"text": "Content without ID"}],
            [],
        )
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_invalid_result_list():
    service, _, _ = create_service()

    try:
        service.reciprocal_rank_fusion(None, [])
        assert False, "Expected ValueError"
    except ValueError:
        pass


def run_tests():
    tests = [
        test_basic_hybrid_retrieval,
        test_rrf_score_calculation,
        test_chunk_present_in_both_engines,
        test_relevance_ranking,
        test_custom_top_k,
        test_dense_and_sparse_top_k,
        test_tenant_isolation,
        test_document_filter,
        test_empty_query,
        test_empty_tenant,
        test_invalid_top_k,
        test_invalid_rrf_k,
        test_invalid_dense_top_k,
        test_invalid_sparse_top_k,
        test_empty_results,
        test_duplicate_chunks_in_same_source,
        test_missing_chunk_id,
        test_invalid_result_list,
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
