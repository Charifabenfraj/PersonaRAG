
from bson import ObjectId
from datetime import datetime, timezone
from uuid import uuid4

from backend.app.core.database import get_database


class DocumentRepository:
    """MongoDB repository for tenant documents and document versioning."""

    def __init__(self):
        self.collection = get_database()["documents"]
        self.ensure_version_indexes()

    def ensure_version_indexes(self):
        """Create indexes required for safe document versioning."""

        self.collection.create_index(
            [
                ("tenant_id", 1),
                ("document_group_id", 1),
                ("version", 1),
            ],
            unique=True,
            partialFilterExpression={
                "document_group_id": {"$type": "string"}
            },
            name="unique_document_group_version",
        )

        self.collection.create_index(
            [
                ("tenant_id", 1),
                ("document_group_id", 1),
            ],
            unique=True,
            partialFilterExpression={
                "document_group_id": {"$type": "string"},
                "is_current": True,
            },
            name="unique_current_document_version",
        )

    @staticmethod
    def _to_object_id(document_id: str):
        if not ObjectId.is_valid(document_id):
            raise ValueError("Invalid document ID")

        return ObjectId(document_id)

    @staticmethod
    def _serialize_document(document: dict):
        """Convert MongoDB ObjectId into a public string ID."""

        if document is None:
            return None

        document["id"] = str(document.pop("_id"))

        return document

    def create_document(self, document_data: dict):
        """Create the first version of a logical document."""

        now = datetime.now(timezone.utc)
        document = document_data.copy()

        document["status"] = document.get("status", "uploaded")
        document["document_group_id"] = (
            document.get("document_group_id") or str(uuid4())
        )
        document["version"] = 1
        document["is_current"] = True
        document["previous_version_id"] = None
        document["created_at"] = now
        document["updated_at"] = now

        result = self.collection.insert_one(document)

        return self.get_document_by_id(
            str(result.inserted_id),
            document["tenant_id"],
        )

    def create_new_version(
        self,
        previous_document_id: str,
        tenant_id: str,
        new_document_data: dict,
    ):
        """
        Create a new version while preserving the previous version.

        The old version is marked as non-current and the new version
        is inserted in the same MongoDB transaction.
        """

        previous_object_id = self._to_object_id(previous_document_id)

        client = self.collection.database.client
        now = datetime.now(timezone.utc)

        with client.start_session() as session:
            with session.start_transaction():

                previous = self.collection.find_one(
                    {
                        "_id": previous_object_id,
                        "tenant_id": tenant_id,
                    },
                    session=session,
                )

                if previous is None:
                    raise ValueError("Previous document not found")

                if previous.get("is_current", True) is not True:
                    raise ValueError(
                        "Cannot create a version from a non-current document"
                    )

                document_group_id = (
                    previous.get("document_group_id") or str(uuid4())
                )

                previous_version = previous.get("version", 1)

                update_result = self.collection.update_one(
                    {
                        "_id": previous_object_id,
                        "tenant_id": tenant_id,
                        "version": previous_version,
                        "$or": [
                            {"is_current": True},
                            {"is_current": {"$exists": False}},
                        ],
                    },
                    {
                        "$set": {
                            "document_group_id": document_group_id,
                            "is_current": False,
                            "updated_at": now,
                        }
                    },
                    session=session,
                )

                if update_result.modified_count != 1:
                    raise RuntimeError(
                        "The previous document version could not be updated"
                    )

                new_document = new_document_data.copy()

                # The tenant and version history are controlled by this repository.
                new_document["tenant_id"] = tenant_id
                new_document["document_group_id"] = document_group_id
                new_document["version"] = previous_version + 1
                new_document["is_current"] = True
                new_document["previous_version_id"] = str(
                    previous_object_id
                )

                new_document["status"] = new_document.get(
                    "status", "uploaded"
                )

                new_document["created_at"] = now
                new_document["updated_at"] = now

                result = self.collection.insert_one(
                    new_document,
                    session=session,
                )

                created_document = self.collection.find_one(
                    {
                        "_id": result.inserted_id,
                        "tenant_id": tenant_id,
                    },
                    session=session,
                )

                return self._serialize_document(created_document)

    def get_document_by_id(
        self,
        document_id: str,
        tenant_id: str,
    ):
        """Retrieve one document belonging to a tenant."""

        object_id = self._to_object_id(document_id)

        document = self.collection.find_one({
            "_id": object_id,
            "tenant_id": tenant_id,
        })

        return self._serialize_document(document)

    def get_documents_by_tenant(
        self,
        tenant_id: str,
        skip: int = 0,
        limit: int = 20,
    ):
        """List documents belonging to a tenant."""

        documents = self.collection.find(
            {"tenant_id": tenant_id}
        ).sort(
            "created_at", -1
        ).skip(
            skip
        ).limit(
            limit
        )

        return [
            self._serialize_document(document)
            for document in documents
        ]

    def get_document_versions(
        self,
        document_id: str,
        tenant_id: str,
    ):
        """Retrieve all versions of a logical document."""

        document = self.get_document_by_id(
            document_id,
            tenant_id,
        )

        if document is None:
            return []

        document_group_id = document.get("document_group_id")

        if not document_group_id:
            return [document]

        versions = self.collection.find({
            "tenant_id": tenant_id,
            "document_group_id": document_group_id,
        }).sort(
            "version", 1
        )

        return [
            self._serialize_document(version)
            for version in versions
        ]

    def get_current_document(
        self,
        document_id: str,
        tenant_id: str,
    ):
        """Retrieve the current version of a logical document."""

        document = self.get_document_by_id(
            document_id,
            tenant_id,
        )

        if document is None:
            return None

        document_group_id = document.get("document_group_id")

        if not document_group_id:
            return document

        current = self.collection.find_one({
            "tenant_id": tenant_id,
            "document_group_id": document_group_id,
            "is_current": True,
        })

        return self._serialize_document(current)

    def update_document(
        self,
        document_id: str,
        tenant_id: str,
        update_data: dict,
    ):
        """Update a document without allowing version history changes."""

        object_id = self._to_object_id(document_id)

        protected_fields = {
            "_id",
            "id",
            "tenant_id",
            "uploaded_by",
            "created_at",
            "document_group_id",
            "version",
            "is_current",
            "previous_version_id",
        }

        safe_updates = {
            key: value
            for key, value in update_data.items()
            if key not in protected_fields
        }

        if not safe_updates:
            return self.get_document_by_id(
                document_id,
                tenant_id,
            )

        safe_updates["updated_at"] = datetime.now(timezone.utc)

        self.collection.update_one(
            {
                "_id": object_id,
                "tenant_id": tenant_id,
            },
            {
                "$set": safe_updates,
            },
        )

        return self.get_document_by_id(
            document_id,
            tenant_id,
        )

    def delete_document(
        self,
        document_id: str,
        tenant_id: str,
    ):
        """Delete one document version belonging to a tenant."""

        object_id = self._to_object_id(document_id)

        result = self.collection.delete_one({
            "_id": object_id,
            "tenant_id": tenant_id,
        })

        return result.deleted_count == 1
