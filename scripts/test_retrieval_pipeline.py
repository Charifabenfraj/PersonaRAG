
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock

from ai_engine.retrieval.retrieval_pipeline import RetrievalPipeline


TENANT_ID = "tenant_test_123"
DOCUMENT_ID = "document_test_123"


class TestRetrievalPipeline(TestCase):

    def setUp(self):
        self.analysis = SimpleNamespace(
            original_query="What is machine learning?",
            normalized_query="what is machine learning",
            intent="general_question",
            main_topic="machine learning",
            entities=[],
            expected_answer_type="informational",
            language="en",
            search_required=True,
            confidence=0.95,
            to_dict=lambda: {
                "original_query": "What is machine learning?",
                "normalized_query": "what is machine learning",
                "intent": "general_question",
                "main_topic": "machine learning",
                "language": "en",
                "search_required": True,
                "confidence": 0.95,
            },
        )

        self.rewriting = SimpleNamespace(
            original_query="What is machine learning?",
            rewritten_query="machine learning definition",
            alternative_queries=["definition of machine learning"],
            language="en",
            main_topic="machine learning",
            to_dict=lambda: {
                "original_query": "What is machine learning?",
                "rewritten_query": "machine learning definition",
                "alternative_queries": [
                    "definition of machine learning"
                ],
                "language": "en",
                "main_topic": "machine learning",
            },
        )

        self.chunk = {
            "id": "chunk_1",
            "chunk_id": "chunk_1",
            "tenant_id": TENANT_ID,
            "document_id": DOCUMENT_ID,
            "text": "Machine learning is a branch of artificial intelligence.",
            "score": 0.85,
        }

        self.query_understanding = MagicMock()
        self.query_understanding.analyze.return_value = self.analysis

        self.query_rewriter = MagicMock()
        self.query_rewriter.rewrite.return_value = self.rewriting

        self.hybrid_retrieval = MagicMock()
        self.hybrid_retrieval.search.return_value = [self.chunk]

        self.metadata_filtering = MagicMock()
        self.metadata_filtering.filter_chunks.return_value = [
            self.chunk
        ]

        self.reranker = MagicMock()
        self.reranker.rerank.return_value = [
            {**self.chunk, "rerank_score": 0.95}
        ]

        self.context_constructor = MagicMock()
        self.context_constructor.build_context.return_value = {
            "context": "[Source: document_test_123]\nMachine learning is a branch of artificial intelligence.",
            "chunks": [self.chunk],
            "sources": ["document_test_123"],
            "total_tokens": 20,
            "max_tokens": 3000,
        }

        self.pipeline = RetrievalPipeline(
            query_understanding=self.query_understanding,
            query_rewriter=self.query_rewriter,
            hybrid_retrieval=self.hybrid_retrieval,
            metadata_filtering=self.metadata_filtering,
            reranker=self.reranker,
            context_constructor=self.context_constructor,
        )

    def test_basic_pipeline(self):
        result = self.pipeline.run(
            query="What is machine learning?",
            tenant_id=TENANT_ID,
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["tenant_id"], TENANT_ID)
        self.assertEqual(result["retrieval"]["candidate_count"], 1)
        self.assertEqual(result["retrieval"]["filtered_count"], 1)
        self.assertEqual(result["retrieval"]["reranked_count"], 1)
        self.assertTrue(result["context"]["context"])

    def test_query_analysis_called(self):
        self.pipeline.run(
            query="What is machine learning?",
            tenant_id=TENANT_ID,
        )

        self.query_understanding.analyze.assert_called_once_with(
            "What is machine learning?"
        )

    def test_rewritten_query_used_for_retrieval(self):
        self.pipeline.run(
            query="What is machine learning?",
            tenant_id=TENANT_ID,
        )

        kwargs = self.hybrid_retrieval.search.call_args.kwargs

        self.assertEqual(
            kwargs["query"],
            "machine learning definition",
        )

    def test_original_query_used_for_reranking(self):
        self.pipeline.run(
            query="What is machine learning?",
            tenant_id=TENANT_ID,
        )

        kwargs = self.reranker.rerank.call_args.kwargs

        self.assertEqual(
            kwargs["query"],
            "What is machine learning?",
        )

    def test_tenant_isolation_forwarded(self):
        self.pipeline.run(
            query="What is machine learning?",
            tenant_id=TENANT_ID,
        )

        self.assertEqual(
            self.hybrid_retrieval.search.call_args.kwargs["tenant_id"],
            TENANT_ID,
        )

        self.assertEqual(
            self.metadata_filtering.filter_chunks.call_args.kwargs["tenant_id"],
            TENANT_ID,
        )

        self.assertEqual(
            self.reranker.rerank.call_args.kwargs["tenant_id"],
            TENANT_ID,
        )

        self.assertEqual(
            self.context_constructor.build_context.call_args.kwargs["tenant_id"],
            TENANT_ID,
        )

    def test_document_filter_forwarded(self):
        self.pipeline.run(
            query="What is machine learning?",
            tenant_id=TENANT_ID,
            document_id=DOCUMENT_ID,
        )

        self.assertEqual(
            self.hybrid_retrieval.search.call_args.kwargs["document_id"],
            DOCUMENT_ID,
        )

        self.assertEqual(
            self.metadata_filtering.filter_chunks.call_args.kwargs["document_id"],
            DOCUMENT_ID,
        )

        self.assertEqual(
            self.reranker.rerank.call_args.kwargs["document_id"],
            DOCUMENT_ID,
        )

    def test_greeting_skips_retrieval(self):
        self.analysis.search_required = False

        result = self.pipeline.run(
            query="Hello!",
            tenant_id=TENANT_ID,
        )

        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "search_not_required")
        self.assertEqual(result["candidate_chunks"], [])

        self.query_rewriter.rewrite.assert_not_called()
        self.hybrid_retrieval.search.assert_not_called()
        self.reranker.rerank.assert_not_called()
        self.context_constructor.build_context.assert_not_called()

    def test_empty_results(self):
        self.hybrid_retrieval.search.return_value = []
        self.metadata_filtering.filter_chunks.return_value = []
        self.reranker.rerank.return_value = []

        result = self.pipeline.run(
            query="What is machine learning?",
            tenant_id=TENANT_ID,
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["retrieval"]["candidate_count"], 0)
        self.assertEqual(result["retrieval"]["filtered_count"], 0)
        self.assertEqual(result["retrieval"]["reranked_count"], 0)

    def test_invalid_query(self):
        with self.assertRaises(ValueError):
            self.pipeline.run(
                query="   ",
                tenant_id=TENANT_ID,
            )

    def test_invalid_tenant(self):
        with self.assertRaises(ValueError):
            self.pipeline.run(
                query="What is machine learning?",
                tenant_id=" ",
            )

    def test_invalid_top_k(self):
        with self.assertRaises(ValueError):
            self.pipeline.run(
                query="What is machine learning?",
                tenant_id=TENANT_ID,
                top_k=0,
            )

    def test_missing_service(self):
        with self.assertRaises(ValueError):
            RetrievalPipeline(
                query_understanding=None,
                query_rewriter=self.query_rewriter,
                hybrid_retrieval=self.hybrid_retrieval,
                metadata_filtering=self.metadata_filtering,
                reranker=self.reranker,
                context_constructor=self.context_constructor,
            )


if __name__ == "__main__":
    suite = TestRetrievalPipeline()

    tests = [
        method
        for method in dir(suite)
        if method.startswith("test_")
    ]

    passed = 0

    for test_name in tests:
        test = TestRetrievalPipeline(test_name)
        result = test.defaultTestResult()
        test.run(result)

        if result.wasSuccessful():
            print(f"[PASS] {test_name}")
            passed += 1
        else:
            print(f"[FAIL] {test_name}")

            for error in result.errors:
                print(error[1])

            for failure in result.failures:
                print(failure[1])

    print(f"\n{passed}/{len(tests)} TESTS PASSED")

    if passed != len(tests):
        raise SystemExit(1)
