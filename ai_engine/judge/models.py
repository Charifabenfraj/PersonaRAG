"""
Judge evaluation models for PersonaRAG LLM-as-a-Judge system.

Defines Pydantic models for structured Judge outputs,
evaluation requests, and results validation.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, validator


class JudgeEvaluationRequest(BaseModel):
    """Request model for Judge evaluation."""

    question: str = Field(
        default="",
        min_length=0,
        description="The user's original question.",
    )
    context: str = Field(
        ...,
        min_length=1,
        description="Retrieved document context used to ground the answer.",
    )
    answer: str = Field(
        ...,
        min_length=1,
        description="The generated answer to evaluate.",
    )
    citations: Optional[List[Dict[str, Any]]] = Field(
        None,
        description="Page-level citations from the generated answer.",
    )
    tenant_id: Optional[str] = Field(
        None,
        description="Tenant identifier for isolation.",
    )
    evaluation_version: Optional[str] = Field(
        None,
        description="Version of the evaluation prompt/format.",
    )

    @validator("question")
    def question_must_be_valid(cls, value: str) -> str:
        """Allow empty question for citation-only evaluation."""
        return value.strip() if value else ""

    @validator("context")
    def context_must_not_be_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Context cannot be empty.")
        return value

    @validator("answer")
    def answer_must_not_be_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Answer cannot be empty.")
        return value


class JudgeScore(BaseModel):
    """Individual score for a single evaluation criterion."""

    score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Score between 0.0 and 1.0, where 1.0 is best.",
    )
    explanation: str = Field(
        ...,
        description="Human-readable justification for the score.",
    )

    @validator("score")
    def score_range(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("Score must be between 0.0 and 1.0.")
        return round(value, 2)


class JudgeResult(BaseModel):
    """Complete result from a Judge evaluation."""

    overall_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Weighted overall score (0.0 to 1.0).",
    )
    faithfulness_score: JudgeScore
    relevance_score: JudgeScore
    completeness_score: JudgeScore
    citation_support_score: JudgeScore
    pass_decision: bool = Field(
        ...,
        description="Whether the answer passes all evaluation thresholds.",
    )
    unsupported_claims: List[str] = Field(
        default_factory=list,
        description="Claims in the answer not supported by the context.",
    )
    missing_information: List[str] = Field(
        default_factory=list,
        description="Important information from the question not covered in the answer.",
    )
    citation_verification: Dict[str, Any] = Field(
        default_factory=dict,
        description="Results of citation-to-source-page verification.",
    )
    recommendations: List[str] = Field(
        default_factory=list,
        description="Suggestions for correcting or improving the answer.",
    )
    judge_model: str = Field(
        ...,
        description="Name of the Judge model used (e.g., gemini-1.5-flash).",
    )
    judge_provider: str = Field(
        ...,
        description="Provider of the Judge model (e.g., google, openai, anthropic).",
    )
    prompt_version: str = Field(
        default="1.0",
        description="Version of the evaluation prompt used.",
    )
    evaluation_version: str = Field(
        default="1.0",
        description="Version of the evaluation format.",
    )
    timestamp: Optional[str] = Field(
        None,
        description="ISO-format timestamp when evaluation was performed.",
    )
    retry_attempt: int = Field(
        default=0,
        description="Number of retry/correction attempts made.",
    )
    total_attempts: int = Field(
        default=1,
        description="Total number of evaluation attempts (including retries).",
    )


    @validator("unsupported_claims", "missing_information")
    def limit_items(cls, value: List[str]) -> List[str]:
        """Limit list size to prevent excessively large outputs."""
        return value[:50]


class JudgeStatus(BaseModel):
    """Status summary of a Judge evaluation."""

    status: str = Field(
        ...,
        description="Overall evaluation status (e.g., 'pass', 'fail', 'requires_correction').",
    )
    score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Overall score.",
    )
    requires_correction: bool = Field(
        False,
        description="Whether the answer needs correction/retry.",
    )
    evaluation_version: str = Field(
        default="1.0",
        description="Version of the evaluation used.",
    )


class JudgeMetadata(BaseModel):
    """Metadata tracked for each Judge evaluation."""

    tenant_id: Optional[str] = Field(
        None,
        description="Tenant identifier for multi-tenant isolation.",
    )
    conversation_id: Optional[str] = Field(
        None,
        description="Conversation ID when available.",
    )
    user_id: Optional[str] = Field(
        None,
        description="User identifier when available.",
    )
    judge_model: str = Field(
        ...,
        description="Name of the Judge model used.",
    )
    judge_provider: str = Field(
        ...,
        description="Provider of the Judge model.",
    )
    prompt_version: str = Field(
        default="1.0",
        description="Version of the evaluation prompt.",
    )
    evaluation_version: str = Field(
        default="1.0",
        description="Version of the evaluation format.",
    )
    timestamp: str = Field(
        ...,
        description="ISO-format timestamp when evaluation was performed.",
    )
    retry_attempt: int = Field(
        default=0,
        description="Number of retry/correction attempts made.",
    )
    total_attempts: int = Field(
        default=1,
        description="Total number of evaluation attempts (including retries).",
    )