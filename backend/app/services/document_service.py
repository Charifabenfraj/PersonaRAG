
from backend.app.repositories.document_repository import DocumentRepository


class DocumentService:
    """Business logic for document management."""

    ALLOWED_STATUSES = {
        "uploaded",
        "processing",
        "processed",
        "failed",
    }

    ALLOWED_FILE_TYPES = {
        "pdf",
        "docx",
        "pptx",
        "txt",
        "png",
        "jpg",
        "jpeg",
        "webp",
        "gif",
    }

    REQUIRED_DOCUMENT_FIELDS = {
        "filename",
        "original_filename",
        "file_type",
        "content_type",
        "file_size",
        "tenant_id",
        "uploaded_by",
        "storage_path",
    }

    def __init__(self):
        self.repository = DocumentRepository()

    def _validate_document_data(self, document_data: dict):
        """Validate the data required to create a document."""

        if not isinstance(document_data, dict):
            raise ValueError("Document data must be a dictionary")

        for field in self.REQUIRED_DOCUMENT_FIELDS:
            if field not in document_data:
                raise ValueError(f"Missing required field: {field}")

        if document_data["file_size"] <= 0:
            raise ValueError("File size must be greater than zero")

        if document_data["file_type"] not in self.ALLOWED_FILE_TYPES:
            raise ValueError("Unsupported document file type")

    def create_document(self, document_data: dict):
        """Validate and create the first version of a document."""

        self._validate_document_data(document_data)

        return self.repository.create_document(document_data)

    def create_new_version(
        self,
        previous_document_id: str,
        tenant_id: str,
        new_document_data: dict,
    ):
        """Validate and create a new version of an existing document."""

        self._validate_document_data(new_document_data)

        if not tenant_id:
            raise ValueError("Tenant ID is required")

        # The repository controls tenant ownership and version history.
        # Client-supplied version fields must not be trusted.
        protected_fields = {
            "tenant_id",
            "document_group_id",
            "version",
            "is_current",
            "previous_version_id",
            "created_at",
            "updated_at",
            "id",
            "_id",
        }

        safe_document_data = {
            key: value
            for key, value in new_document_data.items()
            if key not in protected_fields
        }

        return self.repository.create_new_version(
            previous_document_id=previous_document_id,
            tenant_id=tenant_id,
            new_document_data=safe_document_data,
        )

    def get_document(
        self,
        document_id: str,
        tenant_id: str,
    ):
        """Retrieve a document belonging to a tenant."""

        return self.repository.get_document_by_id(
            document_id,
            tenant_id,
        )

    def get_tenant_documents(
        self,
        tenant_id: str,
        skip: int = 0,
        limit: int = 20,
    ):
        """List documents for a tenant."""

        if skip < 0:
            raise ValueError("Skip cannot be negative")

        if limit < 1 or limit > 100:
            raise ValueError("Limit must be between 1 and 100")

        return self.repository.get_documents_by_tenant(
            tenant_id,
            skip,
            limit,
        )

    def get_document_versions(
        self,
        document_id: str,
        tenant_id: str,
    ):
        """Retrieve the complete version history of a document."""

        return self.repository.get_document_versions(
            document_id,
            tenant_id,
        )

    def get_current_document(
        self,
        document_id: str,
        tenant_id: str,
    ):
        """Retrieve the current version of a logical document."""

        return self.repository.get_current_document(
            document_id,
            tenant_id,
        )

    def update_document_status(
        self,
        document_id: str,
        tenant_id: str,
        status: str,
    ):
        """Update document processing status."""

        if status not in self.ALLOWED_STATUSES:
            raise ValueError("Invalid document status")

        return self.repository.update_document(
            document_id,
            tenant_id,
            {"status": status},
        )

    def update_document_metadata(
        self,
        document_id: str,
        tenant_id: str,
        metadata: dict,
    ):
        """Update safe document metadata."""

        allowed_fields = {
            "language",
            "page_count",
            "original_filename",
        }

        safe_metadata = {
            key: value
            for key, value in metadata.items()
            if key in allowed_fields
        }

        if not safe_metadata:
            raise ValueError("No valid metadata fields provided")

        if "page_count" in safe_metadata:
            page_count = safe_metadata["page_count"]

            if page_count is not None and page_count < 1:
                raise ValueError("Page count must be positive")

        return self.repository.update_document(
            document_id,
            tenant_id,
            safe_metadata,
        )

    def delete_document(
        self,
        document_id: str,
        tenant_id: str,
    ):
        """Delete a document record."""

        return self.repository.delete_document(
            document_id,
            tenant_id,
        )
