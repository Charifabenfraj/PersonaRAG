
from bson import ObjectId

from backend.app.core.database import get_database


class UserRepository:
    """Handle database operations for users."""

    def __init__(self):
        self.collection = get_database()["users"]

    @staticmethod
    def _to_object_id(user_id: str):
        """Convert a valid string ID to MongoDB ObjectId."""
        if not isinstance(user_id, str):
            return None

        if not ObjectId.is_valid(user_id):
            return None

        return ObjectId(user_id)

    @staticmethod
    def _normalize_email(email: str):
        """Normalize and validate an email value."""
        if not isinstance(email, str) or not email.strip():
            return None

        return email.strip().lower()

    def get_by_email(self, email: str):
        """Find a user by normalized email."""
        normalized_email = self._normalize_email(email)

        if normalized_email is None:
            return None

        return self.collection.find_one({
            "email": normalized_email
        })

    def get_by_id(self, user_id: str):
        """Find a user by MongoDB ID."""
        object_id = self._to_object_id(user_id)

        if object_id is None:
            return None

        return self.collection.find_one({
            "_id": object_id
        })

    def email_exists(self, email: str) -> bool:
        """Check whether an email is already registered."""
        normalized_email = self._normalize_email(email)

        if normalized_email is None:
            return False

        return self.collection.find_one(
            {"email": normalized_email},
            {"_id": 1}
        ) is not None

    def create_user(self, user_data: dict):
        """Insert a new user into MongoDB."""
        document = user_data.copy()

        normalized_email = self._normalize_email(
            document.get("email")
        )

        if normalized_email is None:
            raise ValueError("A valid email is required.")

        # Prevent callers from supplying their own MongoDB ID.
        document.pop("_id", None)

        document["email"] = normalized_email

        result = self.collection.insert_one(document)

        return self.get_by_id(str(result.inserted_id))

    def update_user(self, user_id: str, update_data: dict):
        """Update user fields without modifying the MongoDB ID."""
        object_id = self._to_object_id(user_id)

        if object_id is None:
            return None

        safe_update_data = update_data.copy()

        # Protect internal and sensitive fields.
        safe_update_data.pop("_id", None)
        safe_update_data.pop("hashed_password", None)

        if "email" in safe_update_data:
            normalized_email = self._normalize_email(
                safe_update_data["email"]
            )

            if normalized_email is None:
                raise ValueError("A valid email is required.")

            safe_update_data["email"] = normalized_email

        if not safe_update_data:
            return self.get_by_id(user_id)

        result = self.collection.update_one(
            {"_id": object_id},
            {"$set": safe_update_data}
        )

        if result.matched_count == 0:
            return None

        return self.get_by_id(user_id)
