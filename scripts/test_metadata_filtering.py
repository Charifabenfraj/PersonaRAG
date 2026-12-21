
from ai_engine.retrieval.metadata_filtering import MetadataFilteringService


class TestMetadataFiltering:

    def setup_method(self):
        self.service = MetadataFilteringService()

        self.chunks = [
            {
                "chunk_id": "chunk_1",
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
                "chunk_index": 0,
                "text": "Introduction to machine learning",
                "token_count": 100,
                "chunking_strategy": "recursive",
                "source_pages": [1, 2],
                "metadata": {
                    "language": "en",
                    "category": "AI",
                    "difficulty": "beginner",
                    "author": {
                        "name": "Alice",
                    },
                },
            },
            {
                "chunk_id": "chunk_2",
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
                "chunk_index": 1,
                "text": "Deep learning neural networks",
                "token_count": 200,
                "chunking_strategy": "semantic",
                "source_pages": [3],
                "metadata": {
                    "language": "en",
                    "category": "AI",
                    "difficulty": "advanced",
                    "author": {
                        "name": "Bob",
                    },
                },
            },
            {
                "chunk_id": "chunk_3",
                "tenant_id": "tenant_A",
                "document_id": "doc_2",
                "chunk_index": 0,
                "text": "Introduction to databases",
                "token_count": 150,
                "chunking_strategy": "recursive",
                "source_pages": [1],
                "metadata": {
                    "language": "fr",
                    "category": "Database",
                    "difficulty": "beginner",
                    "author": {
                        "name": "Alice",
                    },
                },
            },
            {
                "chunk_id": "chunk_4",
                "tenant_id": "tenant_B",
                "document_id": "doc_3",
                "chunk_index": 0,
                "text": "Private information from another tenant",
                "token_count": 120,
                "chunking_strategy": "recursive",
                "source_pages": [1],
                "metadata": {
                    "language": "en",
                    "category": "Private",
                },
            },
        ]

    def test_basic_filtering(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
        )

        assert len(results) == 3
        assert all(
            chunk["tenant_id"] == "tenant_A"
            for chunk in results
        )

    def test_tenant_isolation(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
        )

        assert all(
            chunk["tenant_id"] == "tenant_A"
            for chunk in results
        )

        assert "chunk_4" not in [
            chunk["chunk_id"] for chunk in results
        ]

    def test_tenant_isolation_with_mixed_chunks(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_B",
        )

        assert len(results) == 1
        assert results[0]["chunk_id"] == "chunk_4"

    def test_document_filter(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            document_id="doc_1",
        )

        assert len(results) == 2
        assert all(
            chunk["document_id"] == "doc_1"
            for chunk in results
        )

    def test_chunking_strategy_filter(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            chunking_strategy="recursive",
        )

        assert len(results) == 2
        assert all(
            chunk["chunking_strategy"] == "recursive"
            for chunk in results
        )

    def test_source_pages_filter(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            source_pages=[2],
        )

        assert len(results) == 1
        assert results[0]["chunk_id"] == "chunk_1"

    def test_multiple_source_pages(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            source_pages=[1, 3],
        )

        assert len(results) == 3

    def test_metadata_filter(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            metadata_filters={
                "category": "AI",
            },
        )

        assert len(results) == 2

    def test_nested_metadata_filter(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            metadata_filters={
                "author": {
                    "name": "Alice",
                },
            },
        )

        assert len(results) == 2

    def test_multiple_metadata_filters(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            metadata_filters={
                "language": "en",
                "difficulty": "beginner",
            },
        )

        assert len(results) == 1
        assert results[0]["chunk_id"] == "chunk_1"

    def test_min_token_count(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            min_token_count=150,
        )

        assert len(results) == 2

    def test_max_token_count(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            max_token_count=150,
        )

        assert len(results) == 2

    def test_token_count_range(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            min_token_count=100,
            max_token_count=150,
        )

        assert len(results) == 2

    def test_combined_filters(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="tenant_A",
            document_id="doc_1",
            chunking_strategy="recursive",
            metadata_filters={
                "category": "AI",
            },
            min_token_count=50,
            max_token_count=150,
        )

        assert len(results) == 1
        assert results[0]["chunk_id"] == "chunk_1"

    def test_empty_results(self):
        results = self.service.filter_chunks(
            self.chunks,
            tenant_id="unknown_tenant",
        )

        assert results == []

    def test_empty_chunks(self):
        results = self.service.filter_chunks(
            [],
            tenant_id="tenant_A",
        )

        assert results == []

    def test_empty_tenant(self):
        try:
            self.service.filter_chunks(
                self.chunks,
                tenant_id="",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_top_level_chunks(self):
        try:
            self.service.filter_chunks(
                "invalid",
                tenant_id="tenant_A",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_metadata_filters(self):
        try:
            self.service.filter_chunks(
                self.chunks,
                tenant_id="tenant_A",
                metadata_filters="invalid",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_token_range(self):
        try:
            self.service.filter_chunks(
                self.chunks,
                tenant_id="tenant_A",
                min_token_count=200,
                max_token_count=100,
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass


if __name__ == "__main__":
    test_suite = TestMetadataFiltering()
    test_methods = [
        method
        for method in dir(test_suite)
        if method.startswith("test_")
    ]

    passed = 0
    failed = 0

    for method_name in test_methods:
        test_suite.setup_method()

        try:
            getattr(test_suite, method_name)()
            print(f"[PASS] {method_name}")
            passed += 1

        except Exception as error:
            print(f"[FAIL] {method_name}: {error}")
            failed += 1

    print("\n" + "=" * 45)
    print(f"RESULT: {passed}/{passed + failed} TESTS PASSED")
    print(f"FAILED: {failed}")
    print("=" * 45)

    if failed:
        raise SystemExit(1)
