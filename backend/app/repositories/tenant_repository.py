
from bson import ObjectId
from backend.app.core.database import get_database


class TenantRepository:

    def __init__(self):
        self.collection = get_database()["tenants"]

    @staticmethod
    def _to_object_id(tenant_id: str):
        """Convert a valid string ID to MongoDB ObjectId."""
        if not isinstance(tenant_id, str) or not ObjectId.is_valid(tenant_id):
            return None

        return ObjectId(tenant_id)

    def create_tenant(self, tenant_data: dict):
        document = tenant_data.copy()

        # Prevent callers from supplying their own MongoDB ID.
        document.pop("_id", None)

        result = self.collection.insert_one(document)

        return self.get_by_id(str(result.inserted_id))

    def get_by_id(self, tenant_id: str):
        object_id = self._to_object_id(tenant_id)

        if object_id is None:
            return None

        return self.collection.find_one({"_id": object_id})

    def get_by_slug(self, slug: str):
        if not isinstance(slug, str) or not slug.strip():
            return None

        normalized_slug = slug.strip().lower()

        return self.collection.find_one({
            "slug": normalized_slug
        })

    def update_tenant(self, tenant_id: str, update_data: dict):
        object_id = self._to_object_id(tenant_id)

        if object_id is None:
            return None

        # Protect MongoDB's internal identifier.
        safe_update_data = update_data.copy()
        safe_update_data.pop("_id", None)

        if not safe_update_data:
            return self.get_by_id(tenant_id)

        result = self.collection.update_one(
            {"_id": object_id},
            {"$set": safe_update_data}
        )

        if result.matched_count == 0:
            return None

        return self.get_by_id(tenant_id)

    def delete_tenant(self, tenant_id: str):
        object_id = self._to_object_id(tenant_id)

        if object_id is None:
            return False

        result = self.collection.delete_one({
            "_id": object_id
        })

        return result.deleted_count == 1
