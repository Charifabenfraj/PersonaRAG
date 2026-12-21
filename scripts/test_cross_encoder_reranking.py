
from ai_engine.retrieval.cross_encoder_reranking import (
    CrossEncoderRerankingService,
)


class FakeCrossEncoder:
    """Fake model for unit tests without downloading a real model."""

    def __init__(self, scores):
        self.scores = scores
        self.received_pairs = None

    def predict(
        self,
        pairs,
        batch_size=16,
        show_progress_bar=False,
    ):
        self.received_pairs = pairs
        return self.scores


class TestCrossEncoderReranking:

    def setup_method(self):
        self.chunks = [
            {
                "chunk_id": "chunk_1",
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
                "text": "Introduction to machine learning",
                "score": 0.80,
            },
            {
                "chunk_id": "chunk_2",
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
                "text": "Deep learning and neural networks",
                "score": 0.75,
            },
            {
                "chunk_id": "chunk_3",
                "tenant_id": "tenant_A",
                "document_id": "doc_2",
                "text": "Introduction to databases",
                "score": 0.70,
            },
            {
                "chunk_id": "chunk_4",
                "tenant_id": "tenant_B",
                "document_id": "doc_3",
                "text": "Private information from another tenant",
                "score": 0.95,
            },
        ]

    def make_service(self, scores):
        model = FakeCrossEncoder(scores)

        service = CrossEncoderRerankingService(
            model=model,
            batch_size=8,
        )

        return service, model

    def test_basic_reranking(self):
        service, _ = self.make_service([0.2, 0.9, 0.5])

        results = service.rerank(
            query="What is deep learning?",
            chunks=self.chunks,
            tenant_id="tenant_A",
        )

        assert len(results) == 3
        assert results[0]["chunk_id"] == "chunk_2"
        assert results[1]["chunk_id"] == "chunk_3"
        assert results[2]["chunk_id"] == "chunk_1"

    def test_relevance_ranking(self):
        service, _ = self.make_service([0.1, 0.95, 0.4])

        results = service.rerank(
            query="Explain neural networks",
            chunks=self.chunks,
            tenant_id="tenant_A",
        )

        assert results[0]["chunk_id"] == "chunk_2"
        assert results[0]["rerank_score"] == 0.95

    def test_custom_top_k(self):
        service, _ = self.make_service([0.2, 0.9, 0.5])

        results = service.rerank(
            query="Machine learning",
            chunks=self.chunks,
            tenant_id="tenant_A",
            top_k=2,
        )

        assert len(results) == 2
        assert results[0]["chunk_id"] == "chunk_2"

    def test_tenant_isolation(self):
        service, model = self.make_service([0.2, 0.9, 0.5])

        results = service.rerank(
            query="Private information",
            chunks=self.chunks,
            tenant_id="tenant_A",
        )

        assert len(results) == 3
        assert all(
            chunk["tenant_id"] == "tenant_A"
            for chunk in results
        )

        assert all(
            chunk["chunk_id"] != "chunk_4"
            for chunk in results
        )

        assert len(model.received_pairs) == 3

    def test_document_filter(self):
        service, _ = self.make_service([0.2, 0.9])

        results = service.rerank(
            query="Machine learning",
            chunks=self.chunks,
            tenant_id="tenant_A",
            document_id="doc_1",
        )

        assert len(results) == 2
        assert all(
            chunk["document_id"] == "doc_1"
            for chunk in results
        )

    def test_original_retrieval_score_preserved(self):
        service, _ = self.make_service([0.3, 0.9, 0.5])

        results = service.rerank(
            query="Deep learning",
            chunks=self.chunks,
            tenant_id="tenant_A",
        )

        chunk_2 = next(
            chunk for chunk in results
            if chunk["chunk_id"] == "chunk_2"
        )

        assert chunk_2["score"] == 0.75
        assert chunk_2["rerank_score"] == 0.9

    def test_original_chunks_not_modified(self):
        service, _ = self.make_service([0.2, 0.9, 0.5])

        original = [
            dict(chunk) for chunk in self.chunks
        ]

        service.rerank(
            query="Machine learning",
            chunks=self.chunks,
            tenant_id="tenant_A",
        )

        assert self.chunks == original
        assert "rerank_score" not in self.chunks[0]

    def test_query_is_trimmed(self):
        service, model = self.make_service([0.2, 0.9, 0.5])

        service.rerank(
            query="  Machine learning  ",
            chunks=self.chunks,
            tenant_id="tenant_A",
        )

        assert model.received_pairs[0][0] == "Machine learning"

    def test_empty_results(self):
        service, _ = self.make_service([])

        results = service.rerank(
            query="Machine learning",
            chunks=[],
            tenant_id="tenant_A",
        )

        assert results == []

    def test_unknown_tenant(self):
        service, _ = self.make_service([])

        results = service.rerank(
            query="Machine learning",
            chunks=self.chunks,
            tenant_id="unknown_tenant",
        )

        assert results == []

    def test_empty_query(self):
        service, _ = self.make_service([])

        try:
            service.rerank(
                query=" ",
                chunks=self.chunks,
                tenant_id="tenant_A",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_empty_tenant(self):
        service, _ = self.make_service([])

        try:
            service.rerank(
                query="Machine learning",
                chunks=self.chunks,
                tenant_id="",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_top_k(self):
        service, _ = self.make_service([])

        try:
            service.rerank(
                query="Machine learning",
                chunks=self.chunks,
                tenant_id="tenant_A",
                top_k=0,
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_chunks(self):
        service, _ = self.make_service([])

        try:
            service.rerank(
                query="Machine learning",
                chunks="invalid",
                tenant_id="tenant_A",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_missing_chunk_text(self):
        service, _ = self.make_service([])

        invalid_chunks = [
            {
                "chunk_id": "chunk_invalid",
                "tenant_id": "tenant_A",
                "document_id": "doc_1",
            }
        ]

        try:
            service.rerank(
                query="Machine learning",
                chunks=invalid_chunks,
                tenant_id="tenant_A",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_prediction_count(self):
        service, _ = self.make_service([0.5])

        try:
            service.rerank(
                query="Machine learning",
                chunks=self.chunks,
                tenant_id="tenant_A",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_non_finite_score(self):
        service, _ = self.make_service([0.5, float("nan"), 0.8])

        try:
            service.rerank(
                query="Machine learning",
                chunks=self.chunks,
                tenant_id="tenant_A",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_model_name(self):
        try:
            CrossEncoderRerankingService(model_name=" ")
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_batch_size(self):
        try:
            CrossEncoderRerankingService(batch_size=0)
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_invalid_max_length(self):
        try:
            CrossEncoderRerankingService(max_length=0)
            assert False, "Expected ValueError"
        except ValueError:
            pass


if __name__ == "__main__":
    test_suite = TestCrossEncoderReranking()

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
