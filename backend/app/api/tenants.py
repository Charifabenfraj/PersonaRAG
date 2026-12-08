
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.api.dependencies import (
    CurrentUser,
    get_current_tenant_membership,
)
from backend.app.models.tenant import TenantCreate, TenantPublic
from backend.app.services.tenant_service import TenantService
from backend.app.services.membership_service import MembershipService


router = APIRouter(
    prefix="/tenants",
    tags=["Workspaces"]
)

tenant_service = TenantService()
membership_service = MembershipService()


@router.post(
    "",
    response_model=TenantPublic,
    status_code=status.HTTP_201_CREATED
)
def create_tenant(
    tenant_data: TenantCreate,
    current_user: CurrentUser
):
    """Create a workspace. The creator automatically becomes its owner."""

    try:
        return tenant_service.create_tenant(
            tenant_data=tenant_data,
            user_id=current_user.id
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error)
        )


@router.get("")
def list_tenants(current_user: CurrentUser):
    """List the authenticated user's active workspaces."""

    return membership_service.get_user_workspaces(
        user_id=current_user.id
    )


@router.get(
    "/{tenant_id}",
    response_model=TenantPublic
)
def get_tenant(
    tenant_id: str,
    current_user: CurrentUser,
    membership: Annotated[
        dict,
        Depends(get_current_tenant_membership)
    ]
):
    """Retrieve a workspace only if the user has active membership."""

    tenant = tenant_service.get_tenant(tenant_id)

    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found."
        )

    return tenant
