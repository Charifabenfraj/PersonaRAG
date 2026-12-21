
from ai_engine.retrieval.context_construction import (
    ContextConstructionService,
)


class TestContextConstruction:

    def setup_method(self):
        self.service = ContextConstructionService(
            max_tokens=3000,
            token_counter=lambda text: len(text.split()),
        )

        self.chunks = [
            {
                "chunk_id": "chunk_1",
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
                "text": "Introduction to machine learning",
                "rerank_score": 0.80,
                "source_pages": [1, 2],
            },
            {
                "chunk_id": "chunk_2",
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
                "text": "Deep learning neural networks",
                "rerank_score": 0.95,
                "source_pages": [3],
            },
            {
                "chunk_id": "chunk_3",
                "tenant_id": "tenant_A",
                "document_id": "doc_2",
                "text": "Introduction to databases",
                "rerank_score": 0.70,
                "source_pages": [1],
            },
            {
                "chunk_id": "chunk_4",
                "tenant_id": "tenant_B",
                "document_id": "doc_3",
                "text": "Private information from another tenant",
                "rerank_score": 0.99,
                "source_pages": [1],
            },
        ]

    def test_basic_context_construction(self):
        result = self.service.build_context(
            self.chunks,
            tenant_id="tenant_A",
        )

        assert len(result["chunks"]) == 3
        assert result["context"]
        assert result["total_tokens"] > 0

    def test_reranking_order(self):
        result = self.service.build_context(
            self.chunks,
            tenant_id="tenant_A",
        )

        ids = [
            chunk["chunk_id"]
            for chunk in result["chunks"]
        ]

        assert ids == ["chunk_2", "chunk_1", "chunk_3"]

    def test_tenant_isolation(self):
        result = self.service.build_context(
            self.chunks,
            tenant_id="tenant_A",
        )

        assert all(
            chunk["tenant_id"] == "tenant_A"
            for chunk in result["chunks"]
        )

        assert "chunk_4" not in result["context"]

    def test_document_filter(self):
        result = self.service.build_context(
            self.chunks,
            tenant_id="tenant_A",
            document_id="doc_1",
        )

        assert len(result["chunks"]) == 2
        assert all(
            chunk["document_id"] == "doc_1"
            for chunk in result["chunks"]
        )

    def test_custom_token_budget(self):
        result = self.service.build_context(
            self.chunks,
            tenant_id="tenant_A",
            max_tokens=3000,
        )

        assert result["total_tokens"] <= 3000

    def test_token_budget_enforced(self):
        result = self.service.build_context(
            self.chunks,
            tenant_id="tenant_A",
            max_tokens=15,
        )

        assert result["total_tokens"] <= 15

    def test_skip_large_chunk_and_keep_smaller(self):
        chunks = [
            {
                "chunk_id": "large",
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
                "text": "word " * 100,
                "rerank_score": 0.99,
            },
            {
                "chunk_id": "small",
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
                "text": "small useful passage",
                "rerank_score": 0.80,
            },
        ]

        result = self.service.build_context(
            chunks,
            tenant_id="tenant_A",
            max_tokens=30,
        )

        ids = [
            chunk["chunk_id"]
            for chunk in result["chunks"]
        ]

        assert "large" not in ids
        assert "small" in ids

    def test_duplicate_chunk_id(self):
        chunks = [
            dict(self.chunks[0]),
            {
                **self.chunks[1],
                "chunk_id": "chunk_1",
            },
        ]

        result = self.service.build_context(
            chunks,
            tenant_id="tenant_A",
        )

        assert len(result["chunks"]) == 1

    def test_duplicate_text(self):
        chunks = [
            dict(self.chunks[0]),
            {
                **self.chunks[1],
                "text": "  INTRODUCTION   TO MACHINE LEARNING ",
            },
        ]

        result = self.service.build_context(
            chunks,
            tenant_id="tenant_A",
        )

        assert len(result["chunks"]) == 1

    def test_sources_are_preserved(self):
        result = self.service.build_context(
            self.chunks,
            tenant_id="tenant_A",
        )

        assert len(result["sources"]) == 3
        assert result["sources"][0]["chunk_id"] == "chunk_2"
        assert result["sources"][0]["source_pages"] == [3]

    def test_source_information_in_context(self):
        result = self.service.build_context(
            self.chunks,
            tenant_id="tenant_A",
        )

        assert "Document: doc_1" in result["context"]
        assert "Pages: 3" in result["context"]

    def test_original_chunks_not_modified(self):
        original = [
            dict(chunk) for chunk in self.chunks
        ]

        self.service.build_context(
            self.chunks,
            tenant_id="tenant_A",
        )

        assert self.chunks == original

    def test_empty_chunks(self):
        result = self.service.build_context(
            [],
            tenant_id="tenant_A",
        )

        assert result["chunks"] == []
        assert result["sources"] == []
        assert result["context"] == ""
        assert result["total_tokens"] == 0

    def test_unknown_tenant(self):
        result = self.service.build_context(
            self.chunks,
            tenant_id="unknown",
        )

        assert result["chunks"] == []

    def test_empty_tenant(self):
        try:
            self.service.build_context(
                self.chunks,
                tenant_id="",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_max_tokens(self):
        try:
            self.service.build_context(
                self.chunks,
                tenant_id="tenant_A",
                max_tokens=0,
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_document_id(self):
        try:
            self.service.build_context(
                self.chunks,
                tenant_id="tenant_A",
                document_id=" ",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_chunk_score(self):
        chunks = [
            {
                **self.chunks[0],
                "rerank_score": float("nan"),
            }
        ]

        try:
            self.service.build_context(
                chunks,
                tenant_id="tenant_A",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_chunk_id(self):
        chunks = [
            {
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
                "text": "Some content",
            }
        ]

        try:
            self.service.build_context(
                chunks,
                tenant_id="tenant_A",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_token_counter_result(self):
        service = ContextConstructionService(
            token_counter=lambda text: -1,
        )

        try:
            service.build_context(
                self.chunks,
                tenant_id="tenant_A",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass


if __name__ == "__main__":
    test_suite = TestContextConstruction()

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
