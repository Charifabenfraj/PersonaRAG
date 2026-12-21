
from unittest.mock import MagicMock, patch

from bson import ObjectId

from backend.app.repositories.chunk_repository import ChunkRepository


def create_repository():
    """Create a repository with a mocked MongoDB collection."""

    mock_database = MagicMock()
    mock_collection = MagicMock()
    mock_database.__getitem__.return_value = mock_collection

    with patch(
        "backend.app.repositories.chunk_repository.get_database",
        return_value=mock_database,
    ):
        repository = ChunkRepository()

    return repository, mock_collection


def test_get_chunks_by_tenant():
    repository, collection = create_repository()

    document_id = ObjectId()

    mongo_chunks = [
        {
            "_id": ObjectId(),
            "chunk_id": "chunk-001",
            "tenant_id": "tenant-001",
            "document_id": document_id,
            "chunk_index": 0,
            "text": "Machine Learning introduction",
        }
    ]

    collection.find.return_value.sort.return_value = mongo_chunks

    results = repository.get_chunks_by_tenant("tenant-001")

    assert len(results) == 1
    assert results[0]["chunk_id"] == "chunk-001"
    assert results[0]["tenant_id"] == "tenant-001"
    assert results[0]["document_id"] == str(document_id)

    collection.find.assert_called_once_with({
        "tenant_id": "tenant-001"
    })


def test_tenant_isolation():
    repository, collection = create_repository()

    collection.find.return_value.sort.return_value = []

    repository.get_chunks_by_tenant("tenant-002")

    query = collection.find.call_args.args[0]

    assert query["tenant_id"] == "tenant-002"
    assert "tenant_id" in query


def test_document_filter():
    repository, collection = create_repository()

    document_id = str(ObjectId())

    collection.find.return_value.sort.return_value = []

    repository.get_chunks_by_tenant(
        tenant_id="tenant-001",
        document_id=document_id,
    )

    query = collection.find.call_args.args[0]

    assert query["tenant_id"] == "tenant-001"
    assert query["document_id"] == ObjectId(document_id)


def test_empty_tenant_rejected():
    repository, collection = create_repository()

    try:
        repository.get_chunks_by_tenant(" ")
        assert False, "Expected ValueError"
    except ValueError:
        pass

    collection.find.assert_not_called()


def test_invalid_document_id_rejected():
    repository, collection = create_repository()

    try:
        repository.get_chunks_by_tenant(
            tenant_id="tenant-001",
            document_id="invalid-id",
        )
        assert False, "Expected ValueError"
    except ValueError:
        pass

    collection.find.assert_not_called()


def test_tenant_whitespace_trimmed():
    repository, collection = create_repository()

    collection.find.return_value.sort.return_value = []

    repository.get_chunks_by_tenant(" tenant-001 ")

    query = collection.find.call_args.args[0]

    assert query["tenant_id"] == "tenant-001"


def run_tests():
    tests = [
        test_get_chunks_by_tenant,
        test_tenant_isolation,
        test_document_filter,
        test_empty_tenant_rejected,
        test_invalid_document_id_rejected,
        test_tenant_whitespace_trimmed,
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
