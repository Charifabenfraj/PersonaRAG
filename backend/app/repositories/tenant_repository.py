
from bson import ObjectId
from backend.app.core.database import get_database


class TenantRepository:

    def __init__(self):
        self.collection = get_database()["tenants"]

    def create_tenant(self, tenant_data: dict):
        document = tenant_data.copy()

        result = self.collection.insert_one(document)

        return self.get_by_id(str(result.inserted_id))

    def get_by_id(self, tenant_id: str):
        if not ObjectId.is_valid(tenant_id):
            return None

        return self.collection.find_one({
            "_id": ObjectId(tenant_id)
        })

    def get_by_slug(self, slug: str):
        normalized_slug = slug.strip().lower()

        return self.collection.find_one({
            "slug": normalized_slug
        })

    def update_tenant(self, tenant_id: str, update_data: dict):
        if not ObjectId.is_valid(tenant_id):
            return None

        result = self.collection.update_one(
            {"_id": ObjectId(tenant_id)},
            {"$set": update_data}
        )

        if result.matched_count == 0:
            return None

        return self.get_by_id(tenant_id)

    def delete_tenant(self, tenant_id: str):
        if not ObjectId.is_valid(tenant_id):
            return False

        result = self.collection.delete_one({
            "_id": ObjectId(tenant_id)
        })

        return result.deleted_count == 1
