from fastapi import APIRouter, HTTPException, status

from backend.app.api.dependencies import CurrentUser
from backend.app.models.membership import (
    MembershipCreate,
    MembershipPublic,
    MembershipStatusUpdate,
)
from backend.app.services.membership_service import MembershipService

from backend.app.models.membership import (
    MembershipCreate,
    MembershipPublic,
    MembershipStatusUpdate,
)

router = APIRouter(
    prefix="/tenants/{tenant_id}/members",
    tags=["Workspace Members"]
)

membership_service = MembershipService()


@router.get(
    "",
    response_model=list[MembershipPublic]
)
def list_members(
    tenant_id: str,
    current_user: CurrentUser
):
    try:
        return membership_service.get_tenant_members(
            actor_user_id=current_user.id,
            tenant_id=tenant_id
        )

    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found."
        )

    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this workspace."
        )


@router.post(
    "",
    response_model=MembershipPublic,
    status_code=status.HTTP_201_CREATED
)
def add_member(
    tenant_id: str,
    member_data: MembershipCreate,
    current_user: CurrentUser
):
    try:
        return membership_service.add_member(
            actor_user_id=current_user.id,
            user_id=member_data.user_id,
            tenant_id=tenant_id,
            role=member_data.role
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        )

    except PermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error)
        )


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def remove_member(
    tenant_id: str,
    user_id: str,
    current_user: CurrentUser
):
    try:
        membership_service.remove_member(
            actor_user_id=current_user.id,
            user_id=user_id,
            tenant_id=tenant_id
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error)
        )

    except PermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error)
        )



@router.patch(
    "/{user_id}/status",
    response_model=MembershipPublic
)
def update_member_status(
    tenant_id: str,
    user_id: str,
    status_data: MembershipStatusUpdate,
    current_user: CurrentUser
):
    try:
        return membership_service.update_membership_status(
            actor_user_id=current_user.id,
            user_id=user_id,
            tenant_id=tenant_id,
            new_status=status_data.status
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error)
        )

    except PermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error)
        )
