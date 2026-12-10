
from datetime import datetime, timezone

from bson import ObjectId

from backend.app.core.database import get_database


class DocumentContentRepository:
    """MongoDB repository for extracted and cleaned document contents."""

    def __init__(self):
        self.collection = get_database()["document_contents"]

        # One current extracted content per tenant and document.
        self.collection.create_index(
            [
                ("tenant_id", 1),
                ("document_id", 1)
            ],
            unique=True,
            name="unique_tenant_document_content"
        )

    @staticmethod
    def _to_object_id(document_id: str):
        if not ObjectId.is_valid(document_id):
            raise ValueError("Invalid document ID")

        return ObjectId(document_id)

    def save_content(
        self,
        document_id: str,
        tenant_id: str,
        content_data: dict
    ):
        """Create or replace extracted and cleaned document content."""

        object_id = self._to_object_id(document_id)
        now = datetime.now(timezone.utc)

        document = {
            "document_id": object_id,
            "tenant_id": tenant_id,
            "text": content_data["text"],
            "pages": content_data.get("pages", []),
            "metadata": content_data.get("metadata", {}),
            "page_count": content_data.get("page_count", 0),
            "profile": content_data.get("profile", {}),
            "updated_at": now,
        }

        # Store cleaned content when provided.
        if "cleaned_text" in content_data:
            document["cleaned_text"] = content_data["cleaned_text"]

        if "cleaned_pages" in content_data:
            document["cleaned_pages"] = content_data["cleaned_pages"]

        self.collection.update_one(
            {
                "document_id": object_id,
                "tenant_id": tenant_id
            },
            {
                "$set": document,
                "$setOnInsert": {
                    "created_at": now
                }
            },
            upsert=True
        )

        return self.get_content(document_id, tenant_id)

    def get_content(
        self,
        document_id: str,
        tenant_id: str
    ):
        """Retrieve extracted content belonging to a tenant."""

        object_id = self._to_object_id(document_id)

        content = self.collection.find_one({
            "document_id": object_id,
            "tenant_id": tenant_id
        })

        if content is None:
            return None

        content["id"] = str(content.pop("_id"))
        content["document_id"] = str(content["document_id"])

        return content

    def delete_content(
        self,
        document_id: str,
        tenant_id: str
    ):
        """Delete content belonging to the specified tenant."""

        object_id = self._to_object_id(document_id)

        result = self.collection.delete_one({
            "document_id": object_id,
            "tenant_id": tenant_id
        })

        return result.deleted_count == 1
