
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


DocumentStatus = Literal[
    "uploaded",
    "processing",
    "processed",
    "failed"
]

DocumentFileType = Literal[
    "pdf",
    "docx",
    "pptx",
    "txt",
    "png",
    "jpg",
    "jpeg",
    "webp",
    "gif",
]


class DocumentCreate(BaseModel):
    """Data required to register a new document."""

    filename: str = Field(min_length=1, max_length=255)
    original_filename: str = Field(min_length=1, max_length=255)
    file_type: DocumentFileType
    content_type: str = Field(min_length=1, max_length=100)
    file_size: int = Field(gt=0)
    tenant_id: str = Field(min_length=1)
    uploaded_by: str = Field(min_length=1)
    storage_path: str = Field(min_length=1)


class DocumentPublic(BaseModel):
    """Public representation of a document."""

    model_config = ConfigDict(populate_by_name=True)

    id: str = Field(alias="_id")

    filename: str
    original_filename: str

    file_type: DocumentFileType
    content_type: str
    file_size: int

    tenant_id: str
    uploaded_by: str
    storage_path: str

    status: DocumentStatus = "uploaded"

    # Document versioning
    document_group_id: str | None = None
    version: int = Field(default=1, ge=1)
    is_current: bool = True
    previous_version_id: str | None = None

    language: str | None = None
    page_count: int | None = None

    created_at: datetime
    updated_at: datetime


class DocumentStatusUpdate(BaseModel):
    """Allowed document status update."""

    status: DocumentStatus
