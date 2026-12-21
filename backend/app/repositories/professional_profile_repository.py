from datetime import datetime, timezone

from pymongo import ASCENDING

from backend.app.core.database import get_database


class ProfessionalProfileRepository:
    """MongoDB repository for tenant-scoped professional profiles."""

    def __init__(self):
        self.collection = get_database()["professional_profiles"]
        self.ensure_indexes()

    def ensure_indexes(self):
        """Ensure one professional profile per user and tenant."""

        self.collection.create_index(
            [
                ("user_id", ASCENDING),
                ("tenant_id", ASCENDING),
            ],
            unique=True,
            name="unique_user_tenant_professional_profile",
        )

    @staticmethod
    def _serialize_profile(profile: dict | None):
        """Convert MongoDB ObjectId into a public string ID."""

        if profile is None:
            return None

        profile = profile.copy()
        profile["id"] = str(profile.pop("_id"))

        return profile

    def create_profile(
        self,
        user_id: str,
        tenant_id: str,
        profile_data: dict,
    ):
        """Create a professional profile for one user in one tenant."""

        existing = self.get_profile(user_id, tenant_id)

        if existing is not None:
            raise ValueError(
                "A professional profile already exists for this user "
                "in this workspace."
            )

        now = datetime.now(timezone.utc)

        document = profile_data.copy()

        # Ownership fields are controlled by the repository.
        document.pop("_id", None)
        document.pop("id", None)
        document["user_id"] = user_id
        document["tenant_id"] = tenant_id
        document["created_at"] = now
        document["updated_at"] = now

        result = self.collection.insert_one(document)

        created_profile = self.collection.find_one({
            "_id": result.inserted_id,
            "user_id": user_id,
            "tenant_id": tenant_id,
        })

        return self._serialize_profile(created_profile)

    def get_profile(
        self,
        user_id: str,
        tenant_id: str,
    ):
        """Retrieve a profile belonging to one user in one tenant."""

        profile = self.collection.find_one({
            "user_id": user_id,
            "tenant_id": tenant_id,
        })

        return self._serialize_profile(profile)

    def update_profile(
        self,
        user_id: str,
        tenant_id: str,
        update_data: dict,
    ):
        """Update only allowed profile fields for the specified owner."""

        protected_fields = {
            "_id",
            "id",
            "user_id",
            "tenant_id",
            "created_at",
            "updated_at",
        }

        safe_updates = {
            key: value
            for key, value in update_data.items()
            if key not in protected_fields
        }

        if not safe_updates:
            return self.get_profile(user_id, tenant_id)

        safe_updates["updated_at"] = datetime.now(timezone.utc)

        self.collection.update_one(
            {
                "user_id": user_id,
                "tenant_id": tenant_id,
            },
            {
                "$set": safe_updates,
            },
        )

        return self.get_profile(user_id, tenant_id)
