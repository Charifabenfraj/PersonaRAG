
from bson import ObjectId
from backend.app.core.database import get_database


class MembershipRepository:

    def __init__(self):
        self.collection = get_database()["memberships"]

    def create_membership(self, membership_data: dict):
        document = membership_data.copy()

        result = self.collection.insert_one(document)

        return self.get_by_id(str(result.inserted_id))

    def get_by_id(self, membership_id: str):
        if not ObjectId.is_valid(membership_id):
            return None

        return self.collection.find_one({
            "_id": ObjectId(membership_id)
        })

    def get_by_user_and_tenant(
        self,
        user_id: str,
        tenant_id: str
    ):
        if not ObjectId.is_valid(user_id):
            return None

        if not ObjectId.is_valid(tenant_id):
            return None

        return self.collection.find_one({
            "user_id": ObjectId(user_id),
            "tenant_id": ObjectId(tenant_id)
        })

    def get_user_memberships(self, user_id: str):
        if not ObjectId.is_valid(user_id):
            return []

        return list(self.collection.find({
            "user_id": ObjectId(user_id)
        }))

    def get_tenant_members(self, tenant_id: str):
        if not ObjectId.is_valid(tenant_id):
            return []

        return list(self.collection.find({
            "tenant_id": ObjectId(tenant_id)
        }))

    def update_membership(
        self,
        membership_id: str,
        update_data: dict
    ):
        if not ObjectId.is_valid(membership_id):
            return None

        result = self.collection.update_one(
            {"_id": ObjectId(membership_id)},
            {"$set": update_data}
        )

        if result.matched_count == 0:
            return None

        return self.get_by_id(membership_id)

    def delete_membership(self, membership_id: str):
        if not ObjectId.is_valid(membership_id):
            return False

        result = self.collection.delete_one({
            "_id": ObjectId(membership_id)
        })

        return result.deleted_count == 1
