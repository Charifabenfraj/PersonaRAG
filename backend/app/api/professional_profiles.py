from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.api.dependencies import (
    CurrentUser,
    get_current_tenant_membership,
)
from backend.app.models.professional_profile import (
    ProfessionalProfileCreate,
    ProfessionalProfilePublic,
    ProfessionalProfileUpdate,
)
from backend.app.services.professional_profile_service import (
    ProfessionalProfileService,
)


router = APIRouter(
    prefix="/tenants/{tenant_id}/professional-profile",
    tags=["Professional Profile"],
)

profile_service = ProfessionalProfileService()

TenantMembership = Annotated[
    dict,
    Depends(get_current_tenant_membership),
]


@router.post(
    "",
    response_model=ProfessionalProfilePublic,
    response_model_by_alias=False,
    status_code=status.HTTP_201_CREATED,
)
def create_professional_profile(
    tenant_id: str,
    profile_data: ProfessionalProfileCreate,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    """Create the current user's professional profile."""

    try:
        return profile_service.create_profile(
            user_id=current_user.id,
            tenant_id=tenant_id,
            profile_data=profile_data.model_dump(),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        )


@router.get(
    "",
    response_model=ProfessionalProfilePublic,
    response_model_by_alias=False,
)
def get_professional_profile(
    tenant_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    """Retrieve the current user's professional profile."""

    profile = profile_service.get_profile(
        user_id=current_user.id,
        tenant_id=tenant_id,
    )

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Professional profile not found.",
        )

    return profile


@router.patch(
    "",
    response_model=ProfessionalProfilePublic,
    response_model_by_alias=False,
)
def update_professional_profile(
    tenant_id: str,
    profile_data: ProfessionalProfileUpdate,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    """Update the current user's professional profile."""

    try:
        profile = profile_service.update_profile(
            user_id=current_user.id,
            tenant_id=tenant_id,
            update_data=profile_data.model_dump(
                exclude_unset=True
            ),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Professional profile not found.",
        )

    return profile
