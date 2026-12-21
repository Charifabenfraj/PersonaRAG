"""
Independent Judge service for PersonaRAG LLM-as-a-Judge system.

Provides a dedicated, configurable interface for evaluating RAG answers
using a separately configurable model/provider. Keeps Judge logic independent
from answer-generation logic.

Supports:
- Multiple evaluation criteria (faithfulness, relevance, completeness, citation support)
- Structured Pydantic output validation
- Retry and correction strategy
- Tenant-isolated storage of evaluation results
- Versioned prompts and evaluation formats
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from typing import Any, Dict, List, Optional

from pydantic import ValidationError

from ai_engine.judge.models import (
    JudgeEvaluationRequest,
    JudgeResult,
    JudgeScore,
    JudgeStatus,
    JudgeMetadata,
)

from ai_engine.judge.prompts import (
    build_judge_evaluation_prompt,
    build_faithfulness_prompt,
    build_relevance_prompt,
    build_completeness_prompt,
    build_citation_support_prompt,
    PROMPT_VERSION,
    EVALUATION_VERSION,
)

from backend.app.core.config import settings

logger = logging.getLogger(__name__)


class JudgeGenerationError(Exception):
    """Raised when Judge model generation fails."""

    pass


class JudgeService:
    """
    Independent Judge service for evaluating RAG answer quality.

    Key design decisions:
    - Separate from GenerationService (different model/provider)
    - Configuration-driven model selection (via settings or constructor args)
    - Structured Pydantic output with strict validation
    - Tenant-isolated metadata tracking
    - Retry-capable evaluation with limited attempts
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
        client: Any = None,
        max_retries: int = 2,
        evaluation_threshold: float = 0.6,
    ):
        """
        Initialize the Judge service.

        Args:
            api_key: API key for the Judge model provider.
                     Falls back to settings if not provided.
            model: Judge model name (e.g., 'gemini-1.5-flash').
                   Falls back to settings.GEMINI_MODEL or env config.
            provider: Model provider name (e.g., 'google', 'openai').
                      Falls back to settings or defaults.
            client: Pre-configured client instance (for mocking or external clients).
            max_retries: Maximum number of retry attempts if evaluation fails.
            evaluation_threshold: Minimum overall score to pass evaluation.
        """
        self.api_key = api_key or getattr(settings, "JUDGE_API_KEY", None)
        self.model = model or getattr(settings, "JUDGE_MODEL", None)
        self.provider = provider or getattr(settings, "JUDGE_PROVIDER", "google")
        self.max_retries = max_retries
        self.evaluation_threshold = evaluation_threshold

        if client is not None:
            self.client = client
        elif self.api_key:
            self.client = self._create_client(api_key=self.api_key)
        else:
            raise ValueError(
                "Judge API key or configured provider is required."
            )

    def _create_client(self, api_key: str) -> Any:
        """Create and store a model-specific client instance for reuse."""
        provider = self.provider.lower()
        if provider == "google":
            from google import genai
            client = genai.Client(api_key=api_key)
            self.client = client
            return client
        elif provider == "openai":
            import openai
            client = openai.OpenAI(api_key=api_key)
            self.client = client
            return client
        elif provider == "anthropic":
            import anthropic
            client = anthropic.Anthropic(api_key=api_key)
            self.client = client
            return client
        else:
            raise JudgeGenerationError(
                f"Unsupported Judge provider: {provider}"
            )

    def _build_evaluation_prompt(self, request: JudgeEvaluationRequest) -> str:
        """
        Build the evaluation prompt for the Judge model.

        Subclasses or overrides can customize prompts per criterion.
        """
        return build_judge_evaluation_prompt(request, version=PROMPT_VERSION)

    def _parse_judge_output(
        self, raw_output: str
    ) -> JudgeResult:
        """
        Parse and validate the Judge model's raw output into a JudgeResult.

        Handles malformed JSON, missing fields, and unexpected formats
        safely by providing sensible defaults.
        """
        try:
            # Try to extract JSON from the response
            text = raw_output.strip()

            # Attempt to find JSON object in the response
            start = text.find("{")
            end = text.rfind("}") + 1

            if start >= 0 and end > start:
                json_str = text[start:end]
                data = json.loads(json_str)
            else:
                data = json.loads(text)

            # Validate and transform using Pydantic
            result = JudgeResult(**data)

            # Ensure timestamp is set
            if not result.timestamp:
                result.timestamp = datetime.now(timezone.utc).isoformat()

            return result

        except (json.JSONDecodeError, ValidationError, Exception) as exc:
            logger.warning(
                f"Failed to parse Judge output: {type(exc).__name__}: {exc}"
            )
            # Return a minimal valid result with default values
            return JudgeResult(
                overall_score=0.0,
                faithfulness_score=JudgeScore(score=0.0, explanation="Failed to parse Judge output."),
                relevance_score=JudgeScore(score=0.0, explanation="Failed to parse Judge output."),
                completeness_score=JudgeScore(score=0.0, explanation="Failed to parse Judge output."),
                citation_support_score=JudgeScore(score=0.0, explanation="Failed to parse Judge output."),
                pass_decision=False,
                unsupported_claims=[],
                missing_information=[],
                citation_verification={},
                recommendations=["Review and fix Judge output parsing."],
                judge_model=self.model or "unknown",
                judge_provider=self.provider or "unknown",
                timestamp=datetime.now(timezone.utc).isoformat(),
            )

    # ---- Evaluation criteria methods ----

    def evaluate_faithfulness(
        self, question: str, context: str, answer: str
    ) -> JudgeResult:
        """
        Evaluate faithfulness: Does the answer rely only on the retrieved context?

        A faithful answer only contains information that can be verified
        from the provided context. No external knowledge or inventions.

        Args:
            question: The user's original question.
            context: Retrieved document context used to ground the answer.
            answer: The generated answer to evaluate.

        Returns:
            JudgeResult with faithfulness score, explanation,
            unsupported claims, and citation verification.
        """
        prompt = build_faithfulness_prompt(
            question=question,
            context=context,
            answer=answer,
            version=PROMPT_VERSION,
        )
        raw_output = self._call_judge_model(prompt)
        
        # Parse the JSON output and construct JudgeResult
        # with faithfulness-specific fields populated
        try:
            data = json.loads(raw_output)
        except json.JSONDecodeError:
            data = {}
        
        # Extract faithfulness score, defaulting to 0.0
        f_score = 0.0
        if isinstance(data.get("faithfulness_score"), dict):
            f_score = data["faithfulness_score"].get("score", 0.0)
        elif isinstance(data.get("score"), (int, float)):
            f_score = float(data["score"])
        
        # Extract unsupported claims
        unsupported = data.get("unsupported_claims", []) or []
        
        # Build JudgeResult with faithfulness-specific fields
        # and default values for other criteria
        result = JudgeResult(
            overall_score=f_score,  # Will be combined in evaluate_all
            faithfulness_score=JudgeScore(score=f_score, explanation=data.get("explanation", "Faithfulness evaluation")),
            relevance_score=JudgeScore(score=0.5, explanation="Default relevance score"),
            completeness_score=JudgeScore(score=0.5, explanation="Default completeness score"),
            citation_support_score=JudgeScore(score=0.5, explanation="Default citation score"),
            pass_decision=f_score >= self.evaluation_threshold,
            unsupported_claims=unsupported[:50],  # Limit items
            missing_information=[],
            citation_verification=data.get("citation_verification", {}),
            recommendations=data.get("recommendations", ["Review context grounding."]),
            judge_model=self.model or "unknown",
            judge_provider=self.provider or "unknown",
            prompt_version=PROMPT_VERSION,
            evaluation_version=EVALUATION_VERSION,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        
        # Update overall_score with weighted contribution later in evaluate_all
        # For now, set a placeholder that will be overridden
        return result

    def evaluate_relevance(
        self, question: str, answer: str, context: Optional[str] = None
    ) -> JudgeResult:
        """
        Evaluate relevance: Does the answer address the user's question?

        The answer should directly respond to what was asked,
        staying on topic and providing useful information.

        Args:
            question: The user's original question.
            answer: The generated answer to evaluate.
            context: Optional retrieved document context.

        Returns:
            JudgeResult with relevance score, explanation,
            and relevance notes.
        """
        ctx = context or "No additional context provided."
        prompt = build_relevance_prompt(
            question=question,
            answer=answer,
            context=ctx,
            version=PROMPT_VERSION,
        )
        raw_output = self._call_judge_model(prompt)
        
        # Parse the JSON output and construct JudgeResult
        try:
            data = json.loads(raw_output)
        except json.JSONDecodeError:
            data = {}
        
        # Extract relevance score
        r_score = 0.5
        if isinstance(data.get("relevance_score"), dict):
            r_score = data["relevance_score"].get("score", 0.5)
        elif isinstance(data.get("score"), (int, float)):
            r_score = float(data["score"])
        
        # Extract relevance notes
        notes = data.get("relevance_notes", "Relevance evaluation")
        
        result = JudgeResult(
            overall_score=r_score,
            faithfulness_score=JudgeScore(score=0.5, explanation="Default faithfulness"),
            relevance_score=JudgeScore(score=r_score, explanation=notes),
            completeness_score=JudgeScore(score=0.5, explanation="Default completeness"),
            citation_support_score=JudgeScore(score=0.5, explanation="Default citation score"),
            pass_decision=r_score >= self.evaluation_threshold,
            unsupported_claims=[],
            missing_information=data.get("missing_information", []),
            citation_verification=data.get("citation_verification", {}),
            recommendations=[notes],
            judge_model=self.model or "unknown",
            judge_provider=self.provider or "unknown",
            prompt_version=PROMPT_VERSION,
            evaluation_version=EVALUATION_VERSION,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        
        return result

    def evaluate_completeness(
        self, question: str, answer: str, context: str
    ) -> JudgeResult:
        """
        Evaluate completeness: Does the answer cover the important information?

        Checks whether the answer covers key aspects of the question
        that are supported by the context.

        Args:
            question: The user's original question.
            answer: The generated answer to evaluate.
            context: Retrieved document context.

        Returns:
            JudgeResult with completeness score, explanation,
            and missing information.
        """
        prompt = build_completeness_prompt(
            question=question,
            answer=answer,
            context=context,
            version=PROMPT_VERSION,
        )
        raw_output = self._call_judge_model(prompt)
        
        # Parse the JSON output and construct JudgeResult
        try:
            data = json.loads(raw_output)
        except json.JSONDecodeError:
            data = {}
        
        # Extract completeness score
        c_score = 0.5
        if isinstance(data.get("completeness_score"), dict):
            c_score = data["completeness_score"].get("score", 0.5)
        elif isinstance(data.get("score"), (int, float)):
            c_score = float(data["score"])
        
        # Extract missing information
        missing = data.get("missing_information", []) or []
        
        result = JudgeResult(
            overall_score=c_score,
            faithfulness_score=JudgeScore(score=0.5, explanation="Default faithfulness"),
            relevance_score=JudgeScore(score=0.5, explanation="Default relevance"),
            completeness_score=JudgeScore(score=c_score, explanation=data.get("explanation", "Completeness evaluation")),
            citation_support_score=JudgeScore(score=0.5, explanation="Default citation score"),
            pass_decision=c_score >= self.evaluation_threshold,
            unsupported_claims=[],
            missing_information=missing[:50],
            citation_verification=data.get("citation_verification", {}),
            recommendations=data.get("recommendations", ["Expand answer coverage."]),
            judge_model=self.model or "unknown",
            judge_provider=self.provider or "unknown",
            prompt_version=PROMPT_VERSION,
            evaluation_version=EVALUATION_VERSION,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        
        return result

    def evaluate_citation_support(
        self,
        answer: str,
        citations: Optional[List[Dict[str, Any]]],
        context: str,
    ) -> JudgeResult:
        """
        Evaluate citation support: Are citations supported by the cited source pages?

        Verifies that each cited page number/document actually contains
        the information claimed in the answer.

        Args:
            answer: The generated answer to evaluate.
            citations: Page-level citations from the answer.
            context: Retrieved document context for verification.

        Returns:
            JudgeResult with citation support score, explanation,
            and citation verification results.
        """
        citation_list = citations or []
        prompt = build_citation_support_prompt(
            answer=answer,
            citations=citation_list,
            context=context,
            version=PROMPT_VERSION,
        )
        raw_output = self._call_judge_model(prompt)
        
        # Parse the JSON output and construct JudgeResult
        try:
            data = json.loads(raw_output)
        except json.JSONDecodeError:
            data = {}
        
        # Extract citation support score
        cs_score = 0.5
        if isinstance(data.get("citation_support_score"), dict):
            cs_score = data["citation_support_score"].get("score", 0.5)
        elif isinstance(data.get("score"), (int, float)):
            cs_score = float(data["score"])
        
        # Extract unsupported citations
        unsupported_cits = data.get("unsupported_citations", []) or []
        
        # Build citation verification dict
        cv = data.get("citation_verification", {})
        # Ensure each entry has supported and excerpt
        cleaned_cv = {}
        for k, v in cv.items():
            if isinstance(v, dict):
                cleaned_cv[k] = {
                    "supported": v.get("supported", False),
                    "excerpt": v.get("excerpt", "Not verified"),
                }
            else:
                cleaned_cv[k] = {"supported": False, "excerpt": "Not verified"}
        
        result = JudgeResult(
            overall_score=cs_score,
            faithfulness_score=JudgeScore(score=0.5, explanation="Default faithfulness"),
            relevance_score=JudgeScore(score=0.5, explanation="Default relevance"),
            completeness_score=JudgeScore(score=0.5, explanation="Default completeness"),
            citation_support_score=JudgeScore(score=cs_score, explanation=data.get("explanation", "Citation support evaluation")),
            pass_decision=cs_score >= self.evaluation_threshold,
            unsupported_claims=unsupported_cits[:50],
            missing_information=[],
            citation_verification=cleaned_cv,
            recommendations=data.get("recommendations", ["Verify citation-to-source mapping."]),
            judge_model=self.model or "unknown",
            judge_provider=self.provider or "unknown",
            prompt_version=PROMPT_VERSION,
            evaluation_version=EVALUATION_VERSION,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        
        return result

    def _call_judge_model(self, prompt: str) -> str:
        """
        Call the Judge model with the given prompt and return raw output.

        Uses the configured client (Google GenAI, OpenAI, or Anthropic)
        to generate a response. Handles errors and returns the raw text
        for parsing by _parse_judge_output.

        Args:
            prompt: The evaluation prompt to send to the Judge model.

        Returns:
            Raw string output from the Judge model.

        Raises:
            JudgeGenerationError: If the model call fails after retries.
        """
        if self.client is None:
            raise JudgeGenerationError("Judge client not configured.")

        try:
            provider = self.provider.lower()

            if provider == "google":
                response = self.client.models.generate_content(
                    model=self.model or "gemini-1.5-flash",
                    contents=prompt,
                )
                generated_text = response.text

            elif provider == "openai":
                response = self.client.chat.completions.create(
                    model=self.model or "gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                )
                generated_text = response.choices[0].message.content

            elif provider == "anthropic":
                response = self.client.messages.create(
                    model=self.model or "claude-3-haiku-20240307",
                    max_tokens=1000,
                    messages=[{"role": "user", "content": prompt}],
                )
                generated_text = response.content[0].text

            else:
                raise JudgeGenerationError(
                    f"Unsupported Judge provider: {provider}"
                )

            if not generated_text or not generated_text.strip():
                raise JudgeGenerationError(
                    "Judge model returned an empty response."
                )

            return generated_text.strip()

        except JudgeGenerationError:
            raise
        except Exception as exc:
            raise JudgeGenerationError(
                f"Judge model call failed: {type(exc).__name__}: {exc}"
            ) from exc

    def evaluate_all(
        self,
        question: str,
        context: str,
        answer: str,
        citations: Optional[List[Dict[str, Any]]] = None,
    ) -> JudgeResult:
        """
        Run all evaluation criteria and return a combined JudgeResult.

        Evaluates: faithfulness, relevance, completeness, and citation support.
        Makes a pass/fail decision based on the evaluation_threshold.
        """
        # Run all four evaluations
        faithfulness = self.evaluate_faithfulness(question, context, answer)
        relevance = self.evaluate_relevance(question, answer, context)
        completeness = self.evaluate_completeness(question, answer, context)
        citation_support = self.evaluate_citation_support(
            answer, citations, context
        )

        # Compute weighted overall score
        # Weights: faithfulness 40%, relevance 30%, completeness 20%, citation 10%
        weights = [0.4, 0.3, 0.2, 0.1]
        scores = [
            faithfulness.faithfulness_score.score,
            relevance.relevance_score.score,
            completeness.completeness_score.score,
            citation_support.citation_support_score.score,
        ]
        overall_score = round(sum(s * w for s, w in zip(scores, weights)), 2)

        # Pass decision: all individual scores must meet threshold
        all_pass = all(
            s >= self.evaluation_threshold for s in scores
        )
        pass_decision = all_pass and overall_score >= self.evaluation_threshold

        # Gather unsupported claims and missing info from all results
        unsupported_claims = list(
            set(
                faithfulness.unsupported_claims
                + relevance.unsupported_claims
                + completeness.missing_information
            )
        )
        missing_information = list(
            set(completeness.missing_information)
        )
        citation_verification = {
            "citation_support_score": citation_support.citation_support_score.score,
            "details": citation_support.unsupported_claims
            if hasattr(citation_support, "unsupported_claims")
            else [],
        }

        # Build recommendations
        recommendations: List[str] = []
        if not faithfulness.pass_decision:
            recommendations.append(
                "Answer contains unsupported claims - review context grounding."
            )
        if not relevance.pass_decision:
            recommendations.append(
                "Answer may not fully address the user's question - check relevance."
            )
        if not completeness.pass_decision:
            recommendations.append(
                "Answer may be missing important information - expand context coverage."
            )
        if not citation_support.pass_decision:
            recommendations.append(
                "Citations may not be supported by source pages - verify source mapping."
            )

        if not recommendations:
            recommendations.append("Answer passed all evaluation criteria.")

        # Determine overall status
        status = "pass" if pass_decision else "fail"

        return JudgeResult(
            overall_score=overall_score,
            faithfulness_score=faithfulness.faithfulness_score,
            relevance_score=relevance.relevance_score,
            completeness_score=completeness.completeness_score,
            citation_support_score=citation_support.citation_support_score,
            pass_decision=pass_decision,
            unsupported_claims=unsupported_claims,
            missing_information=missing_information,
            citation_verification=citation_verification,
            recommendations=recommendations,
            judge_model=self.model or "unknown",
            judge_provider=self.provider or "unknown",
            prompt_version=getattr(self, "prompt_version", "1.0"),
            evaluation_version=getattr(self, "evaluation_version", "1.0"),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def correct_answer(
        self,
        question: str,
        initial_answer: str,
        judge_feedback: Dict[str, Any],
        context: str,
    ) -> str:
        """
        Correct an answer based on Judge feedback, using the same retrieved context.

        The correction prompt asks the model to:
        - Remove unsupported claims identified by the Judge
        - Add missing information from the context
        - Keep only information that is grounded in the context
        - Preserve the overall helpfulness of the answer

        IMPORTANT: Does NOT perform a new retrieval. Uses the same context that
        was used for the initial evaluation.

        Args:
            question: The original user question.
            initial_answer: The answer that was evaluated and found wanting.
            judge_feedback: Dictionary with Judge feedback including
                "unsupported_claims" and "missing_information".
            context: The retrieved document context (same as used for initial eval).

        Returns:
            A corrected answer string grounded in the context.
        """
        unsupported = judge_feedback.get("unsupported_claims", []) or []
        missing = judge_feedback.get("missing_information", []) or []

        # Build correction prompt
        unsupported_text = "\n".join([f"- {claim}" for claim in unsupported[:5]]) or "None"
        missing_text = "\n".join([f"- {info}" for info in missing[:5]]) or "None"

        correction_prompt = f"""
        [Correction Prompt] FIX THE FOLLOWING ANSWER TO BE MORE GROUNDED IN THE PROVIDED CONTEXT.

        ORIGINAL QUESTION:
        {question}

        INITIAL ANSWER (may contain issues):
        {initial_answer}

        JUDGE FEEDBACK:
        The following claims in the answer are NOT supported by the context:
        {unsupported_text}

        The following important information from the question/context is MISSING from the answer:
        {missing_text}

        CONTEXT (document source - use only this to fix the answer):
        {context}

        INSTRUCTIONS:
        1. Remove any claims that are not directly supported by the context.
        2. Add any missing important information from the context that would help answer the question.
        3. Rephrase the answer to be clearly grounded in the context.
        4. Do NOT introduce new information that is not in the context.
        5. Provide a concise, professional answer.

        CORRECTED ANSWER:
        """

        try:
            response = self.client.models.generate_content(
                model=self.model or "gemini-1.5-flash",
                contents=correction_prompt,
            )
            corrected = response.text.strip()
            # Basic validation: if the corrected answer is empty or identical to initial, fallback
            if not corrected or corrected == initial_answer.strip():
                return initial_answer
            return corrected
        except Exception as exc:
            raise JudgeGenerationError(
                f"Answer correction failed: {type(exc).__name__}: {exc}"
            ) from exc

    def evaluate_with_retry(
        self,
        question: str,
        context: str,
        answer: str,
        citations: Optional[List[Dict[str, Any]]] = None,
    ) -> JudgeResult:
        """
        Evaluate an answer with retry/correction strategy.

        Workflow:
        1. Evaluate the answer using all four criteria.
        2. If the answer passes all thresholds, return the result.
        3. If the answer fails, attempt correction using the same context.
        4. Re-evaluate the corrected answer.
        5. Repeat up to max_retries times.
        6. Return explicit status if maximum attempts are exceeded.

        Key behaviors:
        - The initial answer is generated only once (by the caller).
        - Correction uses the SAME context (no new retrieval).
        - Each corrected answer is re-evaluated before deciding on another retry.
        - Technical errors are distinguished from low evaluation scores.
        - Evaluation history is preserved across attempts.
        """
        last_result: Optional[JudgeResult] = None
        initial_answer_provided = answer is not None

        for attempt in range(self.max_retries + 1):
            try:
                # Evaluate the current answer
                result = self.evaluate_all(
                    question=question,
                    context=context,
                    answer=answer,
                    citations=citations,
                )
                last_result = result

                # If the answer passes all thresholds, return it
                if result.pass_decision:
                    last_result.retry_attempt = attempt
                    last_result.total_attempts = attempt + 1
                    # Preserve the initial answer reference if this was the first attempt
                    if attempt == 0 and initial_answer_provided:
                        # The answer is the initial one, no need to modify
                        pass
                    return result

                # Answer did not pass evaluation - attempt correction
                # (except on the very first attempt if we want to allow a initial retry without correction)
                if attempt == 0:
                    # First attempt failed - try correction
                    judge_feedback = {
                        "unsupported_claims": last_result.unsupported_claims,
                        "missing_information": last_result.missing_information,
                    }
                    try:
                        corrected = self.correct_answer(
                            question=question,
                            initial_answer=answer,
                            judge_feedback=judge_feedback,
                            context=context,
                        )
                        answer = corrected  # Use corrected answer for next evaluation
                        logger.info(
                            f"Judge correction attempt 1: answer revised, "
                            f"re-evaluating..."
                        )
                        # Continue loop to re-evaluate the corrected answer
                        continue
                    except JudgeGenerationError as e:
                        logger.warning(
                            f"Judge answer correction failed: {e}"
                        )
                        # Correction failed - keep the original answer and proceed to
                        # the final verdict
                        break
                else:
                    # Subsequent attempt failed - no more correction attempts
                    break

                # If we get here, we're re-evaluating a corrected answer
                # Check if we've exceeded retry limits
                if attempt >= self.max_retries:
                    break

            except Exception as exc:
                logger.warning(
                    f"Judge evaluation attempt {attempt + 1} failed: {exc}"
                )
                # Technical error - treat as evaluation failure
                if attempt < self.max_retries:
                    continue
                # All attempts failed due to error
                return JudgeResult(
                    overall_score=0.0,
                    faithfulness_score=JudgeScore(
                        score=0.0,
                        explanation=f"Evaluation system error after "
                        f"{self.max_retries + 1} attempts: {exc}",
                    ),
                    relevance_score=JudgeScore(
                        score=0.0,
                        explanation=f"Evaluation system error after "
                        f"{self.max_retries + 1} attempts: {exc}",
                    ),
                    completeness_score=JudgeScore(
                        score=0.0,
                        explanation=f"Evaluation system error after "
                        f"{self.max_retries + 1} attempts: {exc}",
                    ),
                    citation_support_score=JudgeScore(
                        score=0.0,
                        explanation=f"Evaluation system error after "
                        f"{self.max_retries + 1} attempts: {exc}",
                    ),
                    pass_decision=False,
                    unsupported_claims=[],
                    missing_information=[],
                    citation_verification={},
                    recommendations=["Evaluation system error - review configuration."],
                    judge_model=self.model or "unknown",
                    judge_provider=self.provider or "unknown",
                    retry_attempt=self.max_retries,
                    total_attempts=self.max_retries + 1,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )

        # Final verdict after all attempts
        if last_result is not None and not last_result.pass_decision:
            last_result.retry_attempt = self.max_retries
            last_result.total_attempts = self.max_retries + 1
            last_result.requires_correction = True
            return last_result

        # Should not reach here, but return the last result
        return last_result or JudgeResult(
            overall_score=0.0,
            faithfulness_score=JudgeScore(score=0.0, explanation="No evaluation performed."),
            relevance_score=JudgeScore(score=0.0, explanation="No evaluation performed."),
            completeness_score=JudgeScore(score=0.0, explanation="No evaluation performed."),
            citation_support_score=JudgeScore(score=0.0, explanation="No evaluation performed."),
            pass_decision=False,
            unsupported_claims=[],
            missing_information=[],
            citation_verification={},
            recommendations=["No evaluation performed."],
            judge_model=self.model or "unknown",
            judge_provider=self.provider or "unknown",
            timestamp=datetime.now(timezone.utc).isoformat(),
        )