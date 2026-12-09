
from bson import ObjectId

from backend.app.core.database import get_database


class MembershipRepository:

    def __init__(self):
        self.collection = get_database()["memberships"]

    @staticmethod
    def _to_object_id(membership_id: str):
        """Convert a valid string ID to MongoDB ObjectId."""
        if not isinstance(membership_id, str):
            return None

        if not ObjectId.is_valid(membership_id):
            return None

        return ObjectId(membership_id)

    def create_membership(self, membership_data: dict):
        document = membership_data.copy()

        # Prevent callers from supplying their own MongoDB ID.
        document.pop("_id", None)

        result = self.collection.insert_one(document)

        return self.get_by_id(str(result.inserted_id))

    def get_by_id(self, membership_id: str):
        object_id = self._to_object_id(membership_id)

        if object_id is None:
            return None

        return self.collection.find_one({"_id": object_id})

    def get_by_user_and_tenant(
        self,
        user_id: str,
        tenant_id: str
    ):
        user_object_id = self._to_object_id(user_id)
        tenant_object_id = self._to_object_id(tenant_id)

        if user_object_id is None or tenant_object_id is None:
            return None

        return self.collection.find_one({
            "user_id": user_object_id,
            "tenant_id": tenant_object_id
        })

    def get_user_memberships(self, user_id: str):
        user_object_id = self._to_object_id(user_id)

        if user_object_id is None:
            return []

        return list(self.collection.find({
            "user_id": user_object_id
        }))

    def get_tenant_members(self, tenant_id: str):
        tenant_object_id = self._to_object_id(tenant_id)

        if tenant_object_id is None:
            return []

        return list(self.collection.find({
            "tenant_id": tenant_object_id
        }))

    def update_membership(
        self,
        membership_id: str,
        update_data: dict
    ):
        object_id = self._to_object_id(membership_id)

        if object_id is None:
            return None

        safe_update_data = update_data.copy()

        # Protect MongoDB's internal identifier.
        safe_update_data.pop("_id", None)

        if not safe_update_data:
            return self.get_by_id(membership_id)

        result = self.collection.update_one(
            {"_id": object_id},
            {"$set": safe_update_data}
        )

        if result.matched_count == 0:
            return None

        return self.get_by_id(membership_id)

    def delete_membership(self, membership_id: str):
        object_id = self._to_object_id(membership_id)

        if object_id is None:
            return False

        result = self.collection.delete_one({
            "_id": object_id
        })

        return result.deleted_count == 1
