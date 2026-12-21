"""
Evaluation prompts for PersonaRAG LLM-as-a-Judge system.

Versioned prompts for each evaluation criterion:
- Faithfulness: Does the answer rely only on the retrieved context?
- Relevance: Does the answer address the user's question?
- Completeness: Does the answer cover the important information?
- Citation support: Are citations supported by the cited source pages?

Prompts are designed to make the Judge distinguish between:
- Supported facts, unsupported claims, and missing information.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ai_engine.judge.models import JudgeEvaluationRequest


# Prompt version for this release
PROMPT_VERSION = "1.0"
EVALUATION_VERSION = "1.0"


class PromptError(ValueError):
    """Raised when a prompt receives invalid input."""


def _validate_question(value: str) -> str:
    """Validate question field - allow empty for citation-only evaluation."""
    return value.strip() if value else ""


def build_faithfulness_prompt(
    question: str,
    context: str,
    answer: str,
    version: str = PROMPT_VERSION,
) -> str:
    """
    Build the faithfulness evaluation prompt.

    Checks if the answer relies only on the retrieved context.
    Distinguishes between supported facts, unsupported claims, and
    information from outside the context.
    """
    if not question or not question.strip():
        raise PromptError("Question cannot be empty.")
    if not context or not context.strip():
        raise PromptError("Context cannot be empty.")
    if not answer or not answer.strip():
        raise PromptError("Answer cannot be empty.")

    return f"""
    [Evaluation Prompt - Version {version}] FAITHFULNESS

    You are an evaluator checking whether a generated answer is grounded
    solely in the provided document context. Your task is to determine
    if the answer contains only information that can be verified from the
    context, or if it makes claims that go beyond what is documented.

    USER QUESTION:
    {question}

    DOCUMENT CONTEXT:
    {context}

    GENERATED ANSWER:
    {answer}

    EVALUATION CRITERIA:
    - Does every factual claim in the answer have direct support in the context?
    - Are there any claims that introduce external knowledge not present in the context?
    - Does the answer correctly paraphrase or quote the context, or does it invent information?
    - Would a reader be able to verify all statements by checking the context?

    Respond with a JSON object having these fields:
    {{
        "score": <float 0.0 to 1.0>,
        "explanation": "<string justification>",
        "unsupported_claims": [
            "<claim 1 not in context>",
            "<claim 2 not in context>"
        ],
        "citation_verification": {{
            "<citation_id>": "<supporting context excerpt or 'not found'>"
        }}
    }}
    """.strip()


def build_relevance_prompt(
    question: str,
    answer: str,
    context: Optional[str] = None,
    version: str = PROMPT_VERSION,
) -> str:
    """
    Build the relevance evaluation prompt.

    Checks if the answer directly addresses the user's question,
    staying on topic and providing useful information.
    """
    if not question or not question.strip():
        raise PromptError("Question cannot be empty.")
    if not answer or not answer.strip():
        raise PromptError("Answer cannot be empty.")

    context_str = context or "No additional context provided."

    return f"""
    [Evaluation Prompt - Version {version}] RELEVANCE

    You are evaluating whether a generated answer effectively addresses
    the user's question. Determine if the answer stays on topic, directly
    responds to what was asked, and provides relevant information.

    USER QUESTION:
    {question}

    DOCUMENT CONTEXT (if applicable):
    {context_str}

    GENERATED ANSWER:
    {answer}

    EVALUATION CRITERIA:
    - Does the answer directly address the user's question?
    - Does the answer stay on topic, or does it drift into unrelated subjects?
    - Is the information provided useful and pertinent to the question?
    - Does the answer avoid including irrelevant or tangential information?

    Respond with a JSON object having these fields:
    {{
        "score": <float 0.0 to 1.0>,
        "explanation": "<string justification>",
        "relevance_notes": "<key observations about topic alignment>"
    }}
    """.strip()


def build_completeness_prompt(
    question: str,
    answer: str,
    context: str,
    version: str = PROMPT_VERSION,
) -> str:
    """
    Build the completeness evaluation prompt.

    Checks if the answer covers the important information from the
    question that is supported by the context.
    """
    if not question or not question.strip():
        raise PromptError("Question cannot be empty.")
    if not context or not context.strip():
        raise PromptError("Context cannot be empty.")
    if not answer or not answer.strip():
        raise PromptError("Answer cannot be empty.")

    return f"""
    [Evaluation Prompt - Version {version}] COMPLETENESS

    You are evaluating whether a generated answer covers the important
    information needed to answer the user's question, given the document
    context. Determine if any key aspects of the question are missing
    from the answer.

    USER QUESTION:
    {question}

    DOCUMENT CONTEXT:
    {context}

    GENERATED ANSWER:
    {answer}

    EVALUATION CRITERIA:
    - Does the answer cover all key information from the question that
      is present in the context?
    - Are there any important aspects of the question that are missing
      from the answer?
    - Is the answer sufficiently detailed, or does it oversimplify?
    - Would someone reading the answer miss critical information?

    Respond with a JSON object having these fields:
    {{
        "score": <float 0.0 to 1.0>,
        "explanation": "<string justification>",
        "missing_information": [
            "<important aspect not covered>"
        ]
    }}
    """.strip()


def build_citation_support_prompt(
    answer: str,
    citations: List[Dict[str, Any]],
    context: str,
    version: str = PROMPT_VERSION,
) -> str:
    """
    Build the citation support evaluation prompt.

    Verifies that each cited page number/document actually contains
    the information claimed in the answer.
    """
    if not answer or not answer.strip():
        raise PromptError("Answer cannot be empty.")
    if not citations or not isinstance(citations, list):
        raise PromptError("Citations must be a non-empty list.")

    # Format citations for the prompt
    citations_text = "\n"
    for i, citation in enumerate(citations, 1):
        doc_id = citation.get("document_id", "unknown")
        pages = citation.get("page_numbers", [])
        citations_text += f"  {i}. Document: {doc_id}, Pages: {pages}\n"

    return f"""
    [Evaluation Prompt - Version {version}] CITATION SUPPORT

    You are verifying that citations in a generated answer are supported
    by the cited source pages. Check that each page number/document
    reference accurately supports the corresponding part of the answer.

    GENERATED ANSWER:
    {answer}

    CITATIONS TO verify:
    {citations_text}

    DOCUMENT CONTEXT (full context for reference):
    {context}

    EVALUATION CRITERIA:
    - For each citation, does the specified page/section actually contain
      the information cited in the answer?
    - Are any citations pointing to pages that don't support the claimed
      information (misattributed citations)?
    - Are there any claims in the answer that lack any citation support?
    - Would a reader be able to locate and verify the cited information?

    Respond with a JSON object having these fields:
    {{
        "score": <float 0.0 to 1.0>,
        "explanation": "<string justification>",
        "citation_verification": {{
            "<citation_id>": {{
                "supported": <boolean>,
                "excerpt": "<text from page supporting the claim or 'not found'>"
            }}
        }},
        "unsupported_citations": [
            "<citation reference that lacks support>"
        ]
    }}
    """.strip()


def _validate_question(value: str) -> str:
    """Validate question field - allow empty for citation-only evaluation."""
    return value.strip() if value else ""


def build_judge_evaluation_prompt(
    request: JudgeEvaluationRequest,
    version: str = PROMPT_VERSION,
) -> str:
    """
    Build a comprehensive evaluation prompt covering all criteria.

    Combines faithfulness, relevance, completeness, and citation support
    into a single prompt for the Judge model.
    """
    _question = _validate_question(request.question)

    if not _question and not request.citations:
        raise PromptError("Question is required when no citations are provided.")

    if not request.context or not request.context.strip():
        raise PromptError("Context cannot be empty.")

    if not request.answer or not request.answer.strip():
        raise PromptError("Answer cannot be empty.")

    # Format citations if provided
    citations_section = ""
    if request.citations and isinstance(request.citations, list):
        citations_section = "\nCITATIONS TO VERIFY:\n"
        for i, citation in enumerate(request.citations, 1):
            doc_id = citation.get("document_id", "unknown")
            pages = citation.get("page_numbers", [])
            citations_section += f"  {i}. Document: {doc_id}, Pages: {pages}\n"

    return f"""
    [Evaluation Prompt - Version {version}] COMPREHENSIVE JUDGE EVALUATION

    You are an expert evaluator for a Retrieval-Augmented Generation (RAG)
    system. Your role is to assess the quality of generated answers across
    multiple criteria. Be thorough, strict, and objective.

    USER QUESTION:
    {request.question}

    DOCUMENT CONTEXT:
    {request.context}

    GENERATED ANSWER:
    {request.answer}

    {citations_section}

    EVALUATION CRITERIA - Rate each from 0.0 (worst) to 1.0 (best):

    1. FAITHFULNESS: Does the answer rely only on the retrieved context?
       - No information outside the context is invented or assumed.
       - All factual claims can be verified from the context.
       - Score: |

    2. RELEVANCE: Does the answer address the user's question?
       - The answer directly responds to what was asked.
       - Stays on topic without drifting into unrelated subjects.
       - Score: |

    3. COMPLETENESS: Does the answer cover the important information?
       - Key aspects of the question are covered.
       - No critical information from the context is omitted.
       - Score: |

    4. CITATION SUPPORT: Are citations supported by the cited source pages?
       - Each cited document/page actually contains the claimed information.
       - No misattributed or phantom citations.
       - Score: |

    INSTRUCTIONS:
    - Rate each criterion independently on a 0.0 to 1.0 scale.
    - Be strict: hallucinations, external knowledge, and unsupported claims
      should lower scores.
    - Provide specific explanations for each score.
    - List any unsupported claims or missing information.
    - Identify any citations that are not supported by their source pages.

    Respond with a single JSON object with these exact fields:
    {{
        "overall_score": <float 0.0 to 1.0>,
        "faithfulness_score": <float 0.0 to 1.0>,
        "relevance_score": <float 0.0 to 1.0>,
        "completeness_score": <float 0.0 to 1.0>,
        "citation_support_score": <float 0.0 to 1.0>,
        "pass_decision": <boolean>,
        "unsupported_claims": ["<claim 1>", "<claim 2>"],
        "missing_information": ["<aspect 1>", "<aspect 2>"],
        "citation_verification": {{
            "<citation_id>": {{"supported": <boolean>, "excerpt": "<text>"}}
        }},
        "recommendations": ["<fix suggestion 1>", "<fix suggestion 2>"],
        "judge_model": "<model name>",
        "judge_provider": "<provider name>"
    }}
    """.strip()


# Convenience function to get prompt version
def get_prompt_version() -> str:
    """Return the current evaluation prompt version."""
    return PROMPT_VERSION


def get_evaluation_version() -> str:
    """Return the current evaluation data version."""
    return EVALUATION_VERSION