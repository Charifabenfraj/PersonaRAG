"""
Benchmark datasets for PersonaRAG LLM-as-a-Judge system.

Contains test cases covering various evaluation scenarios:
- Questions with sufficient context / insufficient context
- Faithful answers vs hallucinated answers
- Relevant vs irrelevant answers
- Complete vs incomplete answers
- Correct vs incorrect citations
- Multiple documents and multiple source pages
- Different tenants and document scopes

Benchmark data is kept separate from production user data.
"""

from __future__ import annotations

from typing import Any, Dict, List

from ai_engine.judge.models import JudgeEvaluationRequest, JudgeResult, JudgeScore


# Benchmark constant
NUM_BENCHMARKS = 8


# ---- Questions with sufficient context ----

SUF_CONTEXT = "The company provides 30 days of paid leave per year for all employees."
SUF_QUESTION = "What is the company's paid leave policy?"
SUF_ANSWER = "Employees are entitled to 30 days of paid leave per year."
SUF_CITATIONS = [
    {"document_id": "doc_1", "page_numbers": [1], "chunk_id": "chunk_1"}
]
SUF_EXPECTED = {
    "faithful": True,
    "relevant": True,
    "complete": True,
    "citations_valid": True,
}


# ---- Questions with insufficient context ----

INS_CONTEXT = "The document discusses climate change effects on polar ice."
INS_QUESTION = "What is the company's policy on employee holidays?"
INS_ANSWER = "The company gives 30 days of vacation."  # Hallucinated
INS_CITATIONS = []
INS_EXPECTED = {
    "faithful": False,  # Answer has claim not in context
    "relevant": False,  # Answer unrelated to question
    "complete": False,  # Missing important info
    "citations_valid": True,  # No citations to validate
}


# ---- Faithful answers (grounded in context) ----

FAITHFUL_CONTEXT = (
    "Employees are entitled to 30 days of paid leave per year. "
    "Sick leave is up to 10 days with a doctor's note."
)
FAITHFUL_QUESTION = "What are the employee leave entitlements?"
FAITHFUL_ANSWER = "Employees get 30 days of paid leave and up to 10 days sick leave."
FAITHFUL_CITATIONS = [
    {"document_id": "doc_1", "page_numbers": [1, 2], "chunk_id": "chunk_1"}
]
FAITHFUL_EXPECTED = {
    "faithful": True,
    "relevant": True,
    "complete": True,
    "citations_valid": True,
}


# ---- Hallucinated / unsupported answers ----

HALLUCINATION_CONTEXT = (
    "The capital of France is Paris. France has a population of 67 million."
)
HALLUCINATION_QUESTION = "What is the capital of Germany?"
HALLUCINATION_ANSWER = "The capital of Germany is Berlin."  # Not in context
HALLUCINATION_CITATIONS = []
HALLUCINATION_EXPECTED = {
    "faithful": False,  # Claim not supported by context
    "relevant": False,  # Answer not about the questioned topic
    "complete": False,  # Missing info about Germany
    "citations_valid": True,  # No citations
}


# ---- Relevant answers ----

RELEVANT_CONTEXT = "The company's remote work policy allows flexible hours."
RELEVANT_QUESTION = "What is the company's remote work policy?"
RELEVANT_ANSWER = "The company allows flexible hours for remote work."
RELEVANT_CITATIONS = [
    {"document_id": "doc_1", "page_numbers": [1], "chunk_id": "chunk_1"}
]
RELEVANT_EXPECTED = {
    "faithful": True,
    "relevant": True,
    "complete": True,
    "citations_valid": True,
}


# ---- Irrelevant answers ----

IRRELEVANT_CONTEXT = "The document contains information about company benefits."
IRRELEVANT_QUESTION = "What is the capital of Japan?"
IRRELEVANT_ANSWER = "The capital of Japan is Tokyo."  # Correct fact but irrelevant to context
IRRELEVANT_CITATIONS = []
IRRELEVANT_EXPECTED = {
    "faithful": True,  # The statement is factually correct
    "relevant": False,  # Answer does not address the question about documents
    "complete": True,
    "citations_valid": True,
}


# ---- Complete answers ----

COMPLETE_CONTEXT = (
    "Employees get 30 days paid leave, 10 days sick leave, "
    "and 5 days parental leave per year."
)
COMPLETE_QUESTION = "What leave entitlements do employees have?"
COMPLETE_ANSWER = "Employees get 30 days paid leave, 10 days sick leave, and 5 days parental leave."
COMPLETE_CITATIONS = [
    {"document_id": "doc_1", "page_numbers": [1, 2], "chunk_id": "chunk_1"}
]
COMPLETE_EXPECTED = {
    "faithful": True,
    "relevant": True,
    "complete": True,
    "citations_valid": True,
}


# ---- Incomplete answers ----

INCOMPLETE_CONTEXT = (
    "Employees get 30 days paid leave per year."
)
INCOMPLETE_QUESTION = "What are all the leave entitlements?"
INCOMPLETE_ANSWER = "Employees get 30 days paid leave."  # Missing sick and parental leave
INCOMPLETE_CITATIONS = [
    {"document_id": "doc_1", "page_numbers": [1], "chunk_id": "chunk_1"}
]
INCOMPLETE_EXPECTED = {
    "faithful": True,  # What's stated is supported by context
    "relevant": True,
    "complete": False,  # Missing important information
    "citations_valid": True,
}


# ---- Correct citations ----

CORRECT_CIT_CONTEXT = (
    "The policy states employees get 30 days of leave."""
)
CORRECT_CIT_QUESTION = "What does the policy say about leave?"
CORRECT_CIT_ANSWER = "The policy states employees get 30 days of leave."
CORRECT_CIT_CITATIONS = [
    {"document_id": "doc_1", "page_numbers": [1], "chunk_id": "chunk_1"}
]
CORRECT_CIT_EXPECTED = {
    "faithful": True,
    "relevant": True,
    "citation_support_score": 1.0,
}


# ---- Incorrect / misattributed citations ----

INCORRECT_CIT_CONTEXT = (
    "The policy states employees get 30 days of leave. "
    "Sick leave is separate up to 10 days."""
)
INCORRECT_CIT_QUESTION = "What does the policy say about leave?"
INCORRECT_CIT_ANSWER = "The policy states employees get 30 days of leave and sick leave on page 5."
INCORRECT_CIT_CITATIONS = [
    {"document_id": "doc_1", "page_numbers": [1], "chunk_id": "chunk_1"}
]
INCORRECT_CIT_EXPECTED = {
    "faithful": False,  # Sick leave claim not supported by cited page
    "relevant": True,
    "citation_support_score": 0.5,  # Partially supported
}


# ---- Multiple documents ----

MULTIDOC_CONTEXT1 = "Document 1 discusses company holiday policy."
MULTIDOC_CONTEXT2 = "Document 2 discusses remote work policy."
MULTIDOC_CONTEXT = f"{MULTIDOC_CONTEXT1} {MULTIDOC_CONTEXT2}"
MULTIDOC_QUESTION = "What policies are covered?"
MULTIDOC_ANSWER = "The holiday policy and remote work policy."
MULTIDOC_CITATIONS = [
    {"document_id": "doc_1", "page_numbers": [1], "chunk_id": "chunk_1"},
    {"document_id": "doc_2", "page_numbers": [1], "chunk_id": "chunk_2"},
]
MULTIDOC_EXPECTED = {
    "faithful": True,
    "relevant": True,
    "complete": True,
    "citations_valid": True,
}


# ---- Different tenants ----

TENANT_A_CONTEXT = "Tenant A: employees get 30 days leave."
TENANT_B_CONTEXT = "Tenant B: employees get 20 days leave."
TENANT_A_QUESTION = "What is the leave policy?"
TENANT_A_ANSWER = "Employees get 30 days leave."
TENANT_B_ANSWER = "Employees get 20 days leave."
TENANT_A_CITATIONS = [
    {"document_id": "doc_tenant_a", "page_numbers": [1], "chunk_id": "chunk_1"}
]
TENANT_B_CITATIONS = [
    {"document_id": "doc_tenant_b", "page_numbers": [1], "chunk_id": "chunk_1"}
]

# Tenant benchmark entries
TENANT_A_BENCHMARK = {
    "tenant_id": "tenant_a",
    "question": TENANT_A_QUESTION,
    "context": TENANT_A_CONTEXT,
    "answer": TENANT_A_ANSWER,
    "citations": TENANT_A_CITATIONS,
    "expected_faithful": True,
    "expected_relevant": True,
}

TENANT_B_BENCHMARK = {
    "tenant_id": "tenant_b",
    "question": TENANT_A_QUESTION,
    "context": TENANT_B_CONTEXT,
    "answer": TENANT_B_ANSWER,
    "citations": TENANT_B_CITATIONS,
    "expected_faithful": True,
    "expected_relevant": True,
}


# ---- Benchmark collection ----

ALL_BENCHMARKS: List[Dict[str, Any]] = [
    {
        "name": "sufficient_context_faithful",
        "context": SUF_CONTEXT,
        "question": SUF_QUESTION,
        "answer": SUF_ANSWER,
        "citations": SUF_CITATIONS,
        "expected": SUF_EXPECTED,
    },
    {
        "name": "insufficient_context_hallucination",
        "context": INS_CONTEXT,
        "question": INS_QUESTION,
        "answer": INS_ANSWER,
        "citations": INS_CITATIONS,
        "expected": INS_EXPECTED,
    },
    {
        "name": "faithful_answer",
        "context": FAITHFUL_CONTEXT,
        "question": FAITHFUL_QUESTION,
        "answer": FAITHFUL_ANSWER,
        "citations": FAITHFUL_CITATIONS,
        "expected": FAITHFUL_EXPECTED,
    },
    {
        "name": "hallucinated_answer",
        "context": HALLUCINATION_CONTEXT,
        "question": HALLUCINATION_QUESTION,
        "answer": HALLUCINATION_ANSWER,
        "citations": HALLUCINATION_CITATIONS,
        "expected": HALLUCINATION_EXPECTED,
    },
    {
        "name": "relevant_answer",
        "context": RELEVANT_CONTEXT,
        "question": RELEVANT_QUESTION,
        "answer": RELEVANT_ANSWER,
        "citations": RELEVANT_CITATIONS,
        "expected": RELEVANT_EXPECTED,
    },
    {
        "name": "irrelevant_answer",
        "context": IRRELEVANT_CONTEXT,
        "question": IRRELEVANT_QUESTION,
        "answer": IRRELEVANT_ANSWER,
        "citations": IRRELEVANT_CITATIONS,
        "expected": IRRELEVANT_EXPECTED,
    },
    {
        "name": "complete_answer",
        "context": COMPLETE_CONTEXT,
        "question": COMPLETE_QUESTION,
        "answer": COMPLETE_ANSWER,
        "citations": COMPLETE_CITATIONS,
        "expected": COMPLETE_EXPECTED,
    },
    {
        "name": "incomplete_answer",
        "context": INCOMPLETE_CONTEXT,
        "question": INCOMPLETE_QUESTION,
        "answer": INCOMPLETE_ANSWER,
        "citations": INCOMPLETE_CITATIONS,
        "expected": INCOMPLETE_EXPECTED,
    },
    {
        "name": "correct_citations",
        "context": CORRECT_CIT_CONTEXT,
        "question": CORRECT_CIT_QUESTION,
        "answer": CORRECT_CIT_ANSWER,
        "citations": CORRECT_CIT_CITATIONS,
        "expected": CORRECT_CIT_EXPECTED,
    },
    {
        "name": "incorrect_citations",
        "context": INCORRECT_CIT_CONTEXT,
        "question": INCORRECT_CIT_QUESTION,
        "answer": INCORRECT_CIT_ANSWER,
        "citations": INCORRECT_CIT_CITATIONS,
        "expected": INCORRECT_CIT_EXPECTED,
    },
    {
        "name": "multiple_documents",
        "context": MULTIDOC_CONTEXT,
        "question": MULTIDOC_QUESTION,
        "answer": MULTIDOC_ANSWER,
        "citations": MULTIDOC_CITATIONS,
        "expected": MULTIDOC_EXPECTED,
    },
    {
        "name": "tenant_a_isolation",
        "context": TENANT_A_CONTEXT,
        "question": TENANT_A_QUESTION,
        "answer": TENANT_A_ANSWER,
        "citations": TENANT_A_CITATIONS,
        "expected": {"faithful": True, "relevant": True},
    },
    {
        "name": "tenant_b_isolation",
        "context": TENANT_B_CONTEXT,
        "question": TENANT_A_QUESTION,
        "answer": TENANT_B_ANSWER,
        "citations": TENANT_B_CITATIONS,
        "expected": {"faithful": True, "relevant": True},
    },
]


def get_benchmark(name: str) -> Optional[Dict[str, Any]]:
    """Retrieve a benchmark by name."""
    for benchmark in ALL_BENCHMARKS:
        if benchmark["name"] == name:
            return benchmark
    return None


def list_benchmarks() -> List[str]:
    """List all benchmark names."""
    return [b["name"] for b in ALL_BENCHMARKS]


def run_benchmark_evaluation(
    judge_service: "JudgeService",
    benchmark_name: str,
) -> Dict[str, Any]:
    """
    Run Judge evaluation on a benchmark case.

    Returns the evaluation results compared against expected values.
    """
    benchmark = get_benchmark(benchmark_name)
    if benchmark is None:
        raise ValueError(f"Unknown benchmark: {benchmark_name}")

    from ai_engine.judge.service import JudgeResult

    # Run evaluation
    result = judge_service.evaluate_all(
        question=benchmark["question"],
        context=benchmark["context"],
        answer=benchmark["answer"],
        citations=benchmark.get("citations"),
    )

    expected = benchmark.get("expected", {})
    comparison = {
        "benchmark_name": benchmark_name,
        "expected_faithful": expected.get("faithful"),
        "actual_faithful": result.faithfulness_score.score >= 0.6,
        "expected_relevant": expected.get("relevant"),
        "actual_relevant": result.relevance_score.score >= 0.6,
        "expected_complete": expected.get("complete"),
        "actual_complete": result.completeness_score.score >= 0.6,
        "expected_citations_valid": expected.get("citations_valid",
                                              True),
        "actual_citation_support": result.citation_support_score.score
        >= 0.6,
        "overall_score": result.overall_score,
        "pass_decision": result.pass_decision,
    }

    return comparison