
from fastapi import APIRouter, HTTPException, status
from backend.app.api.dependencies import CurrentUser

from backend.app.models.user import (
    UserRegister,
    UserLogin,
    UserPublic,
)
from backend.app.models.token import TokenResponse
from backend.app.services.auth_service import AuthService


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

auth_service = AuthService()


@router.post(
    "/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED
)
def register(user_data: UserRegister):
    """Register a new user."""

    try:
        return auth_service.register_user(user_data)

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error)
        )


@router.post(
    "/login",
    response_model=TokenResponse
)
def login(login_data: UserLogin):
    """Authenticate a user and return a JWT."""

    try:
        return auth_service.login_user(login_data)

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error)
        )

@router.get("/me")
def get_me(current_user: CurrentUser):
    """
    Return the currently authenticated user.
    """
    return current_user