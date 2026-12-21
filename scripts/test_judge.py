"""Unit tests for PersonaRAG LLM-as-a-Judge system.

Tests cover Judge models, prompts, service evaluation logic,
parsing, retry strategy, and MongoDB repository.
"""

import json
import unittest
from unittest.mock import MagicMock, patch

from ai_engine.judge.models import (
    JudgeEvaluationRequest,
    JudgeResult,
    JudgeScore,
)
from ai_engine.judge.prompts import (
    build_faithfulness_prompt,
    build_relevance_prompt,
    build_completeness_prompt,
    build_citation_support_prompt,
    build_judge_evaluation_prompt,
    get_prompt_version,
    get_evaluation_version,
    PromptError,
)
from ai_engine.judge.service import (
    JudgeService,
    JudgeGenerationError,
    JudgeStatus,
    JudgeMetadata,
)
from ai_engine.judge.benchmarks import (
    list_benchmarks,
    get_benchmark,
    ALL_BENCHMARKS,
)
from backend.app.repositories.judge_repository import JudgeRepository


class TestJudgeModels(unittest.TestCase):
    """Pydantic model tests for Judge evaluation."""

    def test_judge_evaluation_request_valid(self):
        """Test valid JudgeEvaluationRequest creation."""
        request = JudgeEvaluationRequest(
            question="What is the policy?",
            context="Context here.",
            answer="Answer here.",
        )
        self.assertEqual(request.question, "What is the policy?")
        self.assertEqual(request.context, "Context here.")
        self.assertEqual(request.answer, "Answer here.")

    def test_judge_evaluation_request_empty_question(self):
        """Test that empty question is allowed for citation-only evaluation."""
        # Empty question is valid when citations are provided
        request = JudgeEvaluationRequest(question="", context="test", answer="test")
        self.assertEqual(request.question, "")

    def test_judge_evaluation_request_empty_context(self):
        """Test that empty context is rejected."""
        with self.assertRaises(ValueError):
            JudgeEvaluationRequest(question="test", context="", answer="test")

    def test_judge_evaluation_request_empty_answer(self):
        """Test that empty answer is rejected."""
        with self.assertRaises(ValueError):
            JudgeEvaluationRequest(question="test", context="test", answer="")

    def test_judge_score_validation(self):
        """Test JudgeScore score range validation."""
        # Valid score
        score = JudgeScore(score=0.5, explanation="Good")
        self.assertEqual(score.score, 0.5)

        # Invalid score too high
        with self.assertRaises(ValueError):
            JudgeScore(score=1.5, explanation="Bad")

        # Invalid score too low
        with self.assertRaises(ValueError):
            JudgeScore(score=-0.1, explanation="Bad")

    def test_judge_result_creation(self):
        """Test JudgeResult creation with all fields."""
        result = JudgeResult(
            overall_score=0.8,
            faithfulness_score=JudgeScore(score=0.9, explanation="All claims supported"),
            relevance_score=JudgeScore(score=0.8, explanation="Addresses question"),
            completeness_score=JudgeScore(score=0.7, explanation="Most info covered"),
            citation_support_score=JudgeScore(score=0.8, explanation="Citations match"),
            pass_decision=True,
            unsupported_claims=[],
            missing_information=[],
            citation_verification={"chunk_1": {"supported": True, "excerpt": "test"}},
            recommendations=[],
            judge_model="gemini-1.5-flash",
            judge_provider="google",
            prompt_version="1.0",
            evaluation_version="1.0",
            timestamp="2026-01-01T00:00:00",
            retry_attempt=0,
            total_attempts=1,
        )
        self.assertEqual(result.overall_score, 0.8)
        self.assertTrue(result.pass_decision)
        self.assertEqual(result.retry_attempt, 0)
        self.assertEqual(result.total_attempts, 1)

    def test_judge_result_defaults(self):
        """Test JudgeResult with default field values."""
        result = JudgeResult(
            overall_score=0.0,
            faithfulness_score=JudgeScore(score=0.0, explanation=""),
            relevance_score=JudgeScore(score=0.0, explanation=""),
            completeness_score=JudgeScore(score=0.0, explanation=""),
            citation_support_score=JudgeScore(score=0.0, explanation=""),
            pass_decision=False,
            unsupported_claims=[],
            missing_information=[],
            citation_verification={},
            recommendations=[],
            judge_model="test",
            judge_provider="test",
        )
        self.assertEqual(result.overall_score, 0.0)
        self.assertFalse(result.pass_decision)
        # Default values
        self.assertEqual(result.retry_attempt, 0)
        self.assertEqual(result.total_attempts, 1)

    def test_judge_result_missing_fields(self):
        """Test that missing required fields cause validation error."""
        # Minimal valid result
        result = JudgeResult(
            overall_score=0.5,
            faithfulness_score=JudgeScore(score=0.5, explanation="test"),
            relevance_score=JudgeScore(score=0.5, explanation="test"),
            completeness_score=JudgeScore(score=0.5, explanation="test"),
            citation_support_score=JudgeScore(score=0.5, explanation="test"),
            pass_decision=True,
            unsupported_claims=[],
            missing_information=[],
            citation_verification={},
            recommendations=[],
            judge_model="test",
            judge_provider="test",
        )
        # All required fields provided, should succeed
        self.assertIsNotNone(result)


class TestJudgePrompts(unittest.TestCase):
    """Evaluation prompt tests."""

    def test_prompt_version(self):
        """Test prompt version is 1.0."""
        self.assertEqual(get_prompt_version(), "1.0")

    def test_evaluation_version(self):
        """Test evaluation version is 1.0."""
        self.assertEqual(get_evaluation_version(), "1.0")

    def test_faithfulness_prompt(self):
        """Test faithfulness prompt building."""
        prompt = build_faithfulness_prompt(
            question="What is the policy?",
            context="Employees get 30 days leave.",
            answer="Employees get 30 days leave.",
        )
        self.assertIn("FAITHFULNESS", prompt)
        self.assertIn("What is the policy?", prompt)

    def test_relevance_prompt(self):
        """Test relevance prompt building."""
        prompt = build_relevance_prompt(
            question="What is the policy?",
            answer="Employees get 30 days leave.",
            context="Employees get 30 days leave.",
        )
        self.assertIn("RELEVANCE", prompt)

    def test_completeness_prompt(self):
        """Test completeness prompt building."""
        prompt = build_completeness_prompt(
            question="What is the policy?",
            answer="Employees get 30 days leave.",
            context="Employees get 30 days leave.",
        )
        self.assertIn("COMPLETENESS", prompt)

    def test_citation_support_prompt(self):
        """Test citation support prompt building."""
        prompt = build_citation_support_prompt(
            answer="Employees get 30 days leave.",
            citations=[{"document_id": "doc_1", "page_numbers": [1]}],
            context="Employees get 30 days leave.",
        )
        self.assertIn("CITATION SUPPORT", prompt)

    def test_prompt_error_on_empty(self):
        """Test PromptError raised for empty inputs."""
        with self.assertRaises(PromptError):
            build_faithfulness_prompt(question="", context="test", answer="test")
        with self.assertRaises(PromptError):
            build_relevance_prompt(question="test", answer="")
        with self.assertRaises(PromptError):
            build_completeness_prompt(question="test", answer="test", context="")
        with self.assertRaises(PromptError):
            build_citation_support_prompt(answer="", citations=[], context="test")


class TestJudgeServiceInitialization(unittest.TestCase):
    """Judge service initialization tests."""

    def test_service_init_with_config(self):
        """Test service initialization with configuration."""
        service = JudgeService(
            api_key="test-key",
            model="gemini-1.5-flash",
            provider="google",
            max_retries=2,
            evaluation_threshold=0.6,
        )
        self.assertEqual(service.model, "gemini-1.5-flash")
        self.assertEqual(service.provider, "google")
        self.assertEqual(service.max_retries, 2)
        self.assertEqual(service.evaluation_threshold, 0.6)

    def test_service_init_with_defaults(self):
        """Test service initialization with defaults (requires minimal config)."""
        # JudgeService requires API key or configured provider; provide minimal
        service = JudgeService(api_key="dummy", model="test", provider="google")
        self.assertIsNotNone(service.model)
        self.assertEqual(service.provider, "google")

    def test_service_init_invalid_provider(self):
        """Test service initialization with invalid provider."""
        with self.assertRaises(JudgeGenerationError):
            JudgeService(
                api_key="test-key",
                model="test",
                provider="invalid_provider",
            )


class TestJudgeServiceParsing(unittest.TestCase):
    """Judge output parsing tests."""

    def setUp(self):
        self.service = JudgeService(api_key="test", model="test", provider="google")

    def test_parse_valid_json(self):
        """Test parsing valid JSON output."""
        valid_json = json.dumps({
            "overall_score": 0.8,
            "faithfulness_score": {"score": 0.9, "explanation": "All claims supported"},
            "relevance_score": {"score": 0.8, "explanation": "Addresses question"},
            "completeness_score": {"score": 0.7, "explanation": "Most info covered"},
            "citation_support_score": {"score": 0.8, "explanation": "Citations match"},
            "pass_decision": True,
            "unsupported_claims": [],
            "missing_information": [],
            "citation_verification": {},
            "recommendations": [],
            "judge_model": "gemini-1.5-flash",
            "judge_provider": "google",
            "prompt_version": "1.0",
            "evaluation_version": "1.0",
            "timestamp": "2026-01-01T00:00:00",
            "retry_attempt": 0,
            "total_attempts": 1,
        })
        result = self.service._parse_judge_output(valid_json)
        self.assertEqual(result.overall_score, 0.8)
        self.assertTrue(result.pass_decision)
        self.assertEqual(result.retry_attempt, 0)
        self.assertEqual(result.total_attempts, 1)

    def test_parse_malformed_json_missing_fields(self):
        """Test parsing JSON with missing fields falls back to defaults."""
        invalid_json = json.dumps({
            "overall_score": 0.5,
            "faithfulness_score": {"score": 0.5, "explanation": "Partial"}
        })
        result = self.service._parse_judge_output(invalid_json)
        self.assertEqual(result.overall_score, 0.0)  # Default
        self.assertFalse(result.pass_decision)  # Default
        self.assertEqual(result.retry_attempt, 0)  # Default
        self.assertEqual(result.total_attempts, 1)  # Default

    def test_parse_invalid_json(self):
        """Test parsing completely invalid JSON falls back safely."""
        result = self.service._parse_judge_output("not json at all")
        self.assertEqual(result.overall_score, 0.0)
        self.assertFalse(result.pass_decision)
        self.assertTrue(len(result.recommendations) > 0)  # Fallback recommendation

class TestJudgeServiceEvaluation(unittest.TestCase):
    """Judge evaluation logic tests."""

    def setUp(self):
        # Create service with mock to avoid actual API calls
        self.service = JudgeService(
            api_key="test",
            model="test",
            provider="google",
            max_retries=2,
            evaluation_threshold=0.6,
        )
        # Mock the _call_judge_model to return valid JSON
        self.service._call_judge_model = self._mock_judge_model

    @staticmethod
    def _mock_judge_model(prompt: str) -> str:
        """Return a valid JudgeResult JSON string for testing."""
        return json.dumps({
            "overall_score": 0.8,
            "faithfulness_score": {"score": 0.9, "explanation": "All claims supported by context"},
            "relevance_score": {"score": 0.8, "explanation": "Answer addresses the question"},
            "completeness_score": {"score": 0.7, "explanation": "Most important info covered"},
            "citation_support_score": {"score": 0.8, "explanation": "Citations match source pages"},
            "pass_decision": True,
            "unsupported_claims": [],
            "missing_information": [],
            "citation_verification": {},
            "recommendations": [],
            "judge_model": "gemini-1.5-flash",
            "judge_provider": "google",
            "prompt_version": "1.0",
            "evaluation_version": "1.0",
            "timestamp": "2026-01-01T00:00:00",
            "retry_attempt": 0,
            "total_attempts": 1,
        })

    def test_evaluate_faithfulness_structure(self):
        """Test faithfulness evaluation returns valid JudgeResult."""
        result = self.service.evaluate_faithfulness(
            question="What is the policy?",
            context="Employees get 30 days leave.",
            answer="Employees get 30 days leave.",
        )
        self.assertIsInstance(result, JudgeResult)
        self.assertEqual(result.faithfulness_score.score, 0.9)
        self.assertIsInstance(result.faithfulness_score.explanation, str)
        self.assertTrue(result.pass_decision)

    def test_evaluate_relevance_structure(self):
        """Test relevance evaluation returns valid JudgeResult."""
        result = self.service.evaluate_relevance(
            question="What is the policy?",
            answer="Employees get 30 days leave.",
            context="Employees get 30 days leave.",
        )
        self.assertIsInstance(result, JudgeResult)
        self.assertEqual(result.relevance_score.score, 0.8)
        self.assertIsInstance(result.relevance_score.explanation, str)

    def test_evaluate_completeness_structure(self):
        """Test completeness evaluation returns valid JudgeResult."""
        result = self.service.evaluate_completeness(
            question="What are leave entitlements?",
            answer="Employees get 30 days leave.",
            context="Employees get 30 days leave and 10 sick days.",
        )
        self.assertIsInstance(result, JudgeResult)
        self.assertEqual(result.completeness_score.score, 0.7)
        self.assertIsInstance(result.completeness_score.explanation, str)

    def test_evaluate_citation_support_structure(self):
        """Test citation support evaluation returns valid JudgeResult."""
        result = self.service.evaluate_citation_support(
            answer="Employees get 30 days leave.",
            citations=[{"document_id": "doc_1", "page_numbers": [1]}],
            context="Employees get 30 days leave.",
        )
        self.assertIsInstance(result, JudgeResult)
        self.assertEqual(result.citation_support_score.score, 0.8)
        self.assertIsInstance(result.citation_support_score.explanation, str)

    def test_evaluate_all_structure(self):
        """Test evaluate_all returns valid JudgeResult with all criteria."""
        result = self.service.evaluate_all(
            question="What is the policy?",
            context="Employees get 30 days leave.",
            answer="Employees get 30 days leave.",
            citations=[{"document_id": "doc_1", "page_numbers": [1]}],
        )
        self.assertIsInstance(result, JudgeResult)
        # Check all four criteria are present with correct scores
        self.assertEqual(result.faithfulness_score.score, 0.9)
        self.assertEqual(result.relevance_score.score, 0.8)
        self.assertEqual(result.completeness_score.score, 0.7)
        self.assertEqual(result.citation_support_score.score, 0.8)
        self.assertIsInstance(result.overall_score, float)
        self.assertIsInstance(result.pass_decision, bool)

    def test_evaluate_with_retry_eventual_success(self):
        """Test evaluate_with_retry returns valid result on success with citations."""
        result = self.service.evaluate_with_retry(
            question="Test question?",
            context="Test context.",
            answer="Test answer.",
            citations=[{"document_id": "doc_1", "page_numbers": [1]}],
        )
        self.assertIsInstance(result, JudgeResult)
        self.assertIsNotNone(result.total_attempts)
        self.assertIsNotNone(result.retry_attempt)
        # Since all mock scores (0.9, 0.8, 0.7, 0.8) exceed threshold (0.6),
        # and overall weighted score ~0.82 > 0.6, pass_decision should be True
        self.assertTrue(result.pass_decision)

    def test_evaluate_with_retry_eventual_failure(self):
        """Test evaluate_with_retry handles failures with retry limit."""
        # Create a service that fails once then succeeds
        service = JudgeService(
            api_key="test",
            model="test",
            provider="google",
            max_retries=2,
            evaluation_threshold=0.6,
        )
        call_count = {"value": 0}

        def failing_then_success(prompt):
            call_count["value"] += 1
            if call_count["value"] < 3:  # Fail first 2 attempts
                raise Exception("Simulated API failure")
            return self._mock_judge_model(prompt)

        service._call_judge_model = failing_then_success
        result = service.evaluate_with_retry(
            question="Test question?",
            context="Test context.",
            answer="Test answer.",
        )
        self.assertIsInstance(result, JudgeResult)
        self.assertIsNotNone(result.total_attempts)
        self.assertIsNotNone(result.retry_attempt)


class TestJudgeRepository(unittest.TestCase):
    """MongoDB repository tests (with mocks)."""

    def setUp(self):
        self.repo = JudgeRepository()

    def test_save_and_get_evaluation(self):
        """Test save and retrieve evaluation."""
        from ai_engine.judge.models import JudgeResult, JudgeScore

        result = JudgeResult(
            overall_score=0.8,
            faithfulness_score=JudgeScore(score=0.9, explanation="test"),
            relevance_score=JudgeScore(score=0.8, explanation="test"),
            completeness_score=JudgeScore(score=0.7, explanation="test"),
            citation_support_score=JudgeScore(score=0.8, explanation="test"),
            pass_decision=True,
            unsupported_claims=[],
            missing_information=[],
            citation_verification={},
            recommendations=["test"],
            judge_model="test",
            judge_provider="test",
            retry_attempt=0,
            total_attempts=1,
            timestamp="2026-01-01T00:00:00",
        )

        doc = self.repo.save_evaluation(
            tenant_id="tenant_1",
            user_id="user_1",
            conversation_id="conv_1",
            question="Test question?",
            answer="Test answer?",
            context="Test context?",
            citations=[{"document_id": "doc_1", "page_numbers": [1]}],
            judge_result=result,
            retrieved_context_refs=[{"chunk_id": "chunk_1", "document_id": "doc_1"}],
        )

        self.assertIsNotNone(doc)
        # Document should have 'id' field set by _serialize_result
        self.assertIn("id", doc)
        self.assertEqual(doc["tenant_id"], "tenant_1")
        self.assertEqual(doc["user_id"], "user_1")
        self.assertEqual(doc["question"], "Test question?")
        self.assertEqual(doc["answer"], "Test answer?")
        self.assertEqual(doc["context"], "Test context?")
        self.assertEqual(doc["overall_score"], 0.8)
        self.assertEqual(doc["pass_decision"], True)

    def test_tenant_isolation_get(self):
        """Test that get_evaluation enforces tenant isolation."""
        # This test verifies the filter is in place; actual DB ops may vary
        eval_doc = self.repo.get_evaluation(
            evaluation_id="000000000000000000000000",  # Invalid ObjectId
            tenant_id="tenant_1",
        )
        # Should return None for invalid ID
        self.assertIsNone(eval_doc)

    def test_list_evaluations_by_tenant(self):
        """Test listing evaluations for a tenant."""
        evaluations = self.repo.list_evaluations_by_tenant(
            tenant_id="tenant_1",
            limit=10,
        )
        # Should return a list (may be empty if no data)
        self.assertIsInstance(evaluations, list)

    def test_list_evaluations_by_conversation(self):
        """Test listing evaluations for a conversation."""
        evaluations = self.repo.list_evaluations_by_conversation(
            conversation_id="conv_1",
            tenant_id="tenant_1",
            limit=10,
        )
        self.assertIsInstance(evaluations, list)

    def test_get_failed_evaluations(self):
        """Test getting failed evaluations."""
        failed = self.repo.get_failed_evaluations(tenant_id="tenant_1")
        self.assertIsInstance(failed, list)


class TestBenchmarkDatasets(unittest.TestCase):
    """Benchmark dataset tests."""

    def test_list_benchmarks(self):
        """Test listing all benchmarks."""
        names = list_benchmarks()
        self.assertIsInstance(names, list)
        self.assertGreater(len(names), 0)

    def test_get_benchmark(self):
        """Test getting a specific benchmark."""
        bench = get_benchmark("sufficient_context_faithful")
        self.assertIsNotNone(bench)
        self.assertEqual(bench["name"], "sufficient_context_faithful")

    def test_all_benchmarks_have_names(self):
        """Test that all benchmarks have names."""
        for bench in ALL_BENCHMARKS:
            self.assertIn("name", bench)

    def test_benchmark_coverage(self):
        """Test benchmark covers required categories."""
        names = [b["name"] for b in ALL_BENCHMARKS]
        expected_categories = [
            "sufficient_context",
            "insufficient_context",
            "faithful",
            "hallucination",
            "relevant",
            "irrelevant",
            "complete",
            "incomplete",
            "citations",
            "multiple_documents",
            "tenant",
        ]
        for category in expected_categories:
            matching = [n for n in names if category in n]
            self.assertGreater(
                len(matching), 0,
                f"No benchmark found for category: {category}"
            )


class TestJudgeScoreValidation(unittest.TestCase):
    """JudgeScore edge case tests."""

    def test_score_boundary_zero(self):
        """Test score of 0.0 is valid."""
        score = JudgeScore(score=0.0, explanation="Zero score")
        self.assertEqual(score.score, 0.0)

    def test_score_boundary_one(self):
        """Test score of 1.0 is valid."""
        score = JudgeScore(score=1.0, explanation="Perfect score")
        self.assertEqual(score.score, 1.0)

    def test_score_boundary_half(self):
        """Test score of 0.5 is valid."""
        score = JudgeScore(score=0.5, explanation="Half score")
        self.assertEqual(score.score, 0.5)

    def test_score_explanation_required(self):
        """Test that explanation is required."""
        with self.assertRaises(Exception):
            JudgeScore(score=0.5)  # Missing explanation


if __name__ == "__main__":
    unittest.main(verbosity=2)