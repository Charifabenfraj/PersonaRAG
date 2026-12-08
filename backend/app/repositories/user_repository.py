
from bson import ObjectId
from bson.errors import InvalidId

from backend.app.core.database import get_database


class UserRepository:
    """Handle database operations for users."""

    def __init__(self):
        self.collection = get_database()["users"]

    def get_by_email(self, email: str):
        """Find a user by email."""
        normalized_email = email.strip().lower()

        return self.collection.find_one({
            "email": normalized_email
        })

    def get_by_id(self, user_id: str):
        """Find a user by MongoDB ID."""
        try:
            object_id = ObjectId(user_id)
        except (InvalidId, TypeError):
            return None

        return self.collection.find_one({
            "_id": object_id
        })

    def email_exists(self, email: str) -> bool:
        """Check whether an email is already registered."""
        normalized_email = email.strip().lower()

        return self.collection.find_one(
            {"email": normalized_email},
            {"_id": 1}
        ) is not None

    def create_user(self, user_data: dict):
        """Insert a new user into MongoDB."""
        document = user_data.copy()

        document["email"] = document["email"].strip().lower()

        result = self.collection.insert_one(document)

        return self.get_by_id(str(result.inserted_id))
