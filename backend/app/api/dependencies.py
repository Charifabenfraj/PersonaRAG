
from typing import Annotated, Optional, List

import jwt
from fastapi import Depends, HTTPException, status, Query
from fastapi.security import OAuth2PasswordBearer

from backend.app.core.security import decode_access_token
from backend.app.models.user import UserPublic
from backend.app.repositories.user_repository import UserRepository


# Login endpoint used to obtain an access token
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login"
)


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)]
) -> UserPublic:
    """
    Validate the JWT and retrieve the authenticated user.
    """

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_access_token(token)

        user_id = payload.get("sub")

        if not isinstance(user_id, str) or not user_id:
            raise credentials_exception

    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise credentials_exception

    user_repository = UserRepository()
    user = user_repository.get_by_id(user_id)

    if user is None:
        raise credentials_exception

    if not user.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive."
        )

    return UserPublic(
        id=str(user["_id"]),
        email=user["email"],
        full_name=user.get("full_name"),
        is_active=user["is_active"],
        created_at=user["created_at"],
    )


CurrentUser = Annotated[
    UserPublic,
    Depends(get_current_user)
]


from backend.app.services.membership_service import MembershipService


def get_current_tenant_membership(
    tenant_id: str,
    current_user: CurrentUser,
    required_roles: Optional[List[str]] = Query(
        None,
        description="Optional list of required roles for workspace access",
    )
) -> dict:
    """
    Verify that the authenticated user has active access
    to the requested workspace.
    Optionally enforce required workspace roles.

    The required_roles parameter is treated as an optional query parameter,
    not a request body, to avoid OpenAPI schema pollution.
    """

    membership_service = MembershipService()

    try:
        return membership_service.verify_tenant_access(
            user_id=current_user.id,
            tenant_id=tenant_id,
            required_roles=required_roles
        )

    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found or inactive."
        )

    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this workspace."
        )
