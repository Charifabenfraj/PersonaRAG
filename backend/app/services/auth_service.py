
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from backend.app.models.user import UserRegister, UserPublic, UserLogin
from backend.app.repositories.user_repository import UserRepository
from backend.app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
)


class AuthService:
    """Handle user registration and authentication."""

    def __init__(self):
        self.user_repository = UserRepository()

    def register_user(self, user_data: UserRegister) -> UserPublic:
        """Register a new user securely."""

        email = str(user_data.email).strip().lower()

        if self.user_repository.email_exists(email):
            raise ValueError("An account with this email already exists.")

        hashed_password = hash_password(user_data.password)

        now = datetime.now(timezone.utc)

        user_document = {
            "email": email,
            "hashed_password": hashed_password,
            "full_name": user_data.full_name,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
            "last_login_at": None,
        }

        try:
            user = self.user_repository.create_user(user_document)
        except DuplicateKeyError:
            raise ValueError("An account with this email already exists.")

        if user is None:
            raise RuntimeError("User creation failed.")

        return UserPublic(
            id=str(user["_id"]),
            email=user["email"],
            full_name=user.get("full_name"),
            is_active=user["is_active"],
            created_at=user["created_at"],
        )

    def login_user(self, login_data: UserLogin) -> dict:
        """Authenticate a user and generate an access token."""

        email = str(login_data.email).strip().lower()

        user = self.user_repository.get_by_email(email)

        # Use the same error for unknown emails and wrong passwords.
        if user is None:
            raise ValueError("Incorrect email or password.")

        if not verify_password(
            login_data.password,
            user["hashed_password"]
        ):
            raise ValueError("Incorrect email or password.")

        if not user.get("is_active", False):
            raise ValueError("This account is inactive.")

        # Update last login timestamp
        self.user_repository.collection.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "last_login_at": datetime.now(timezone.utc)
                }
            }
        )

        # Generate JWT using the MongoDB user ID as subject
        access_token = create_access_token(
            subject=str(user["_id"])
        )

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": str(user["_id"]),
                "email": user["email"],
                "full_name": user.get("full_name"),
            }
        }
