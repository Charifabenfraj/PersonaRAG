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
from ai_engine.generation.gemini_service import GeminiService
from ai_engine.generation.prompt_templates import PromptTemplates
from ai_engine.retrieval.retrieval_pipeline import RetrievalPipeline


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

        return generation_service.generate_answer(
            question=request.question,
            tenant_id=tenant_id,
            user_id=user_id,
            conversation_id=request.conversation_id,
            include_citations=request.include_citations,
        )

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        # Keep internal exception details out of the public API response.
        raise HTTPException(
            status_code=500,
            detail="An error occurred while generating the answer.",
        ) from error
