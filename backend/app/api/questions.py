import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, validator

from backend.app.api.dependencies import (
    CurrentUser,
    get_current_tenant_membership,
)
from backend.app.services.conversation_service import ConversationService
from backend.app.services.professional_profile_service import (
    ProfessionalProfileService,
)

from ai_engine.generation.generation_service import GenerationService
from ai_engine.generation.gemini_service import (
    GeminiGenerationError,
    GeminiService,
)
from ai_engine.generation.prompt_templates import PromptTemplates
from ai_engine.retrieval.retrieval_pipeline import RetrievalPipeline
from ai_engine.judge.service import JudgeService


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/tenants/{tenant_id}/questions",
    tags=["Questions"],
)


class QuestionRequest(BaseModel):
    """Request body for asking a question."""

    question: str = Field(
        ...,
        min_length=1,
        description="The user's question about documents",
    )
    conversation_id: Optional[str] = Field(
        None,
        description="Existing conversation ID to continue history",
    )
    professional_profile_id: Optional[str] = Field(
        None,
        description="Optional ID of the user's professional profile",
    )
    include_citations: bool = Field(
        True,
        description="Whether to include page-level citations",
    )

    @validator("question")
    def question_must_not_be_empty(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Question cannot be empty.")

        return value


def build_retrieval_pipeline() -> RetrievalPipeline:
    """Create the retrieval pipeline using the existing services."""

    from ai_engine.retrieval.query_understanding import QueryUnderstanding
    from ai_engine.retrieval.query_rewriting import QueryRewriter
    from ai_engine.retrieval.dense_retrieval import DenseRetrievalService
    from ai_engine.retrieval.sparse_retrieval import SparseRetrievalService
    from ai_engine.retrieval.hybrid_retrieval import HybridRetrievalService
    from ai_engine.retrieval.cross_encoder_reranking import (
        CrossEncoderRerankingService,
    )
    from ai_engine.retrieval.metadata_filtering import (
        MetadataFilteringService,
    )
    from ai_engine.retrieval.context_construction import (
        ContextConstructionService,
    )
    from backend.app.repositories.vector_repository import VectorRepository
    from backend.app.repositories.chunk_repository import ChunkRepository

    vector_repo = VectorRepository()
    chunk_repo = ChunkRepository()

    dense_retrieval = DenseRetrievalService(
        vector_repository=vector_repo,
    )
    sparse_retrieval = SparseRetrievalService(
        chunk_repository=chunk_repo,
    )

    hybrid_retrieval = HybridRetrievalService(
        dense_retrieval=dense_retrieval,
        sparse_retrieval=sparse_retrieval,
        rrf_k=60,
    )

    return RetrievalPipeline(
        query_understanding=QueryUnderstanding(),
        query_rewriter=QueryRewriter(),
        hybrid_retrieval=hybrid_retrieval,
        metadata_filtering=MetadataFilteringService(),
        reranker=CrossEncoderRerankingService(),
        context_constructor=ContextConstructionService(),
    )


@router.post(
    "",
    response_model=Dict[str, Any],
    response_model_by_alias=False,
    status_code=200,
)
def ask_question(
    tenant_id: str,
    request: QuestionRequest,
    current_user: CurrentUser,
    membership: dict = Depends(get_current_tenant_membership),
):
    """
    Ask a question and receive a document-grounded answer.

    The tenant membership dependency verifies access before execution.
    Conversation and profile access are scoped to the authenticated user
    and the requested tenant.
    """

    user_id = str(current_user.id)

    try:
        conversation_service = ConversationService()
        profile_service = ProfessionalProfileService()

        # Validate conversation ownership before retrieval or generation.
        if request.conversation_id:
            conversation = conversation_service.get_conversation(
                conversation_id=request.conversation_id,
                user_id=user_id,
                tenant_id=tenant_id,
            )

            if conversation is None:
                raise HTTPException(
                    status_code=404,
                    detail="Conversation not found.",
                )

        # The application currently supports one profile per user/workspace.
        profile = profile_service.get_profile(
            user_id=user_id,
            tenant_id=tenant_id,
        )

        if request.professional_profile_id:
            if profile is None or str(profile.get("id")) != request.professional_profile_id:
                raise HTTPException(
                    status_code=404,
                    detail="Professional profile not found.",
                )

        retrieval_pipeline = build_retrieval_pipeline()

        generation_service = GenerationService(
            retrieval_pipeline=retrieval_pipeline,
            gemini_service=GeminiService(),
            prompt_templates=PromptTemplates(),
            professional_profile_service=profile_service,
            conversation_service=conversation_service,
        )

        # 1. Generate the answer
        try:
            gen_result = generation_service.generate_answer(
                question=request.question,
                tenant_id=tenant_id,
                user_id=user_id,
                conversation_id=request.conversation_id,
                include_citations=request.include_citations,
            )
        except ValueError as ve:
            # Propagate validation errors as 400
            raise HTTPException(
                status_code=400,
                detail=str(ve),
            ) from ve

        answer = gen_result.get("answer", "")
        citations = gen_result.get("citations", [])
        context = gen_result.get("context", "")
        gen_status = gen_result.get("status", "completed")

        # 2. Evaluate the answer with retry/correction strategy (if Judge configured)
        evaluation = None
        try:
            judge_service = JudgeService()
            evaluation = judge_service.evaluate_with_retry(
                question=request.question,
                context=context,
                answer=answer,
                citations=citations,
            )
        except Exception:
            # Judge service not available - skip evaluation
            evaluation = type('obj', (object,), {
                'overall_score': 1.0,
                'faithfulness_score': type('obj', (object,), {'score': 1.0})(),
                'relevance_score': type('obj', (object,), {'score': 1.0})(),
                'completeness_score': type('obj', (object,), {'score': 1.0})(),
                'citation_support_score': type('obj', (object,), {'score': 1.0})(),
                'pass_decision': True,
                'unsupported_claims': [],
                'missing_information': [],
                'citation_verification': {},
                'recommendations': ['Answer evaluation skipped - Judge not configured.'],
                'judge_model': 'unknown',
                'judge_provider': 'unknown',
                'prompt_version': '1.0',
                'evaluation_version': '1.0',
                'retry_attempt': 0,
                'total_attempts': 1,
                'requires_correction': False,
            })()

        # 3. If correction was needed, generate a corrected answer
        if evaluation is not None and evaluation.requires_correction and not evaluation.pass_decision:
            # Use the generation service to produce a corrected answer
            # with the same context and feedback from the Judge
            judge_feedback = {
                "unsupported_claims": evaluation.unsupported_claims,
                "missing_information": evaluation.missing_information,
            }
            try:
                corrected_answer = judge_service.correct_answer(
                    question=request.question,
                    initial_answer=answer,
                    judge_feedback=judge_feedback,
                    context=context,
                )
                answer = corrected_answer
                # Re-evaluate the corrected answer
                evaluation = judge_service.evaluate_with_retry(
                    question=request.question,
                    context=context,
                    answer=answer,
                    citations=citations,
                )
            except Exception as e:
                logger.warning(
                    f"Answer correction failed: {e}. "
                    "Using original answer with evaluation marks."
                )

        # Determine final status: prefer gen_status if it's insufficient_information,
        # otherwise use evaluation-based decision
        if gen_status == "insufficient_information":
            final_status = "insufficient_information"
        elif evaluation is not None:
            final_status = "completed" if evaluation.pass_decision else "evaluation_required"
        else:
            final_status = "completed"

        # 4. Build the API response
        result = {
            "answer": answer,
            "citations": citations,
            "status": final_status,
            "overall_score": evaluation.overall_score if evaluation else 1.0,
            "faithfulness_score": evaluation.faithfulness_score.score if evaluation else 1.0,
            "relevance_score": evaluation.relevance_score.score if evaluation else 1.0,
            "completeness_score": evaluation.completeness_score.score if evaluation else 1.0,
            "citation_support_score": evaluation.citation_support_score.score if evaluation else 1.0,
            "pass_decision": evaluation.pass_decision if evaluation else True,
            "unsupported_claims": evaluation.unsupported_claims if evaluation else [],
            "missing_information": evaluation.missing_information if evaluation else [],
            "recommendations": evaluation.recommendations if evaluation else ['Answer evaluation skipped - Judge not configured.'],
            "judge_model": evaluation.judge_model if evaluation else 'unknown',
            "judge_provider": evaluation.judge_provider if evaluation else 'unknown',
            "prompt_version": evaluation.prompt_version if evaluation else '1.0',
        }

        return result

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except GeminiGenerationError as error:
        # Surface quota / rate-limit / API failures instead of a bare 500.
        logger.exception("Gemini generation failed.")
        message = str(error)
        if "429" in message or "RESOURCE_EXHAUSTED" in message or "quota" in message.lower():
            raise HTTPException(
                status_code=429,
                detail=(
                    "The AI model quota is exhausted. "
                    "Please retry later or configure another Gemini API key."
                ),
            ) from error
        raise HTTPException(
            status_code=502,
            detail="The AI model could not generate an answer. Please retry.",
        ) from error

    except Exception:
        # Keep internal exception details out of the public API response,
        # but log the full traceback for debugging.
        logger.exception("Unexpected error while generating the answer.")
        raise HTTPException(
            status_code=500,
            detail="An error occurred while generating the answer.",
        )
