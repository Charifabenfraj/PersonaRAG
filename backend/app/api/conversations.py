from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from backend.app.api.dependencies import (
    CurrentUser,
    get_current_tenant_membership,
)
from backend.app.models.conversation import (
    ConversationCreate,
    ConversationMessage,
    ConversationPublic,
)
from backend.app.services.conversation_service import ConversationService


router = APIRouter(
    prefix="/tenants/{tenant_id}/conversations",
    tags=["Conversations"],
)

conversation_service = ConversationService()

TenantMembership = Annotated[
    dict,
    Depends(get_current_tenant_membership),
]


@router.post(
    "",
    response_model=ConversationPublic,
    response_model_by_alias=False,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    tenant_id: str,
    conversation_data: ConversationCreate,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    return conversation_service.create_conversation(
        user_id=current_user.id,
        tenant_id=tenant_id,
        conversation_data=conversation_data.model_dump(),
    )


@router.get(
    "",
    response_model=list[ConversationPublic],
    response_model_by_alias=False,
)
def list_conversations(
    tenant_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
    limit: int = 50,
):
    try:
        return conversation_service.list_conversations(
            user_id=current_user.id,
            tenant_id=tenant_id,
            limit=limit,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )


@router.get(
    "/{conversation_id}",
    response_model=ConversationPublic,
    response_model_by_alias=False,
)
def get_conversation(
    tenant_id: str,
    conversation_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    conversation = conversation_service.get_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id,
        tenant_id=tenant_id,
    )

    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    return conversation


@router.post(
    "/{conversation_id}/messages",
    response_model=ConversationPublic,
    response_model_by_alias=False,
)
def add_conversation_message(
    tenant_id: str,
    conversation_id: str,
    message_data: ConversationMessage,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    conversation = conversation_service.add_message(
        conversation_id=conversation_id,
        user_id=current_user.id,
        tenant_id=tenant_id,
        message_data=message_data.model_dump(),
    )

    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    return conversation


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_conversation(
    tenant_id: str,
    conversation_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    deleted = conversation_service.delete_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id,
        tenant_id=tenant_id,
    )

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
