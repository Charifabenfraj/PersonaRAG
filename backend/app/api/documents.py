
import logging
from pathlib import Path
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse

from backend.app.api.dependencies import (
    CurrentUser,
    get_current_tenant_membership,
)
from backend.app.core.config import settings
from backend.app.core.file_validation import validate_file_content
from backend.app.core.storage import document_storage
from backend.app.models.document import DocumentPublic
from backend.app.services.document_service import DocumentService
from backend.app.tasks.document_task import process_document


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/tenants/{tenant_id}/documents",
    tags=["Documents"],
)

document_service = DocumentService()

TenantMembership = Annotated[
    dict,
    Depends(get_current_tenant_membership),
]


@router.post(
    "",
    response_model=DocumentPublic,
    response_model_by_alias=False,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    tenant_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
    file: Annotated[UploadFile, File(...)],
):
    """Upload and asynchronously process a tenant document."""

    original_filename = Path(file.filename or "").name

    if not original_filename or original_filename in {".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid filename is required.",
        )

    extension = Path(original_filename).suffix.lower()

    allowed_extensions = {
        ext.lower()
        for ext in settings.ALLOWED_DOCUMENT_EXTENSIONS
    }

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported document extension.",
        )

    file_type = extension.lstrip(".")

    max_size = settings.MAX_DOCUMENT_SIZE_MB * 1024 * 1024

    content = await file.read(max_size + 1)

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        )

    if len(content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Document exceeds the maximum allowed size.",
        )

    if not validate_file_content(file_type, content):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match its extension.",
        )

    content_type = file.content_type or "application/octet-stream"

    await file.seek(0)

    stored_file = await document_storage.save_file(
        tenant_id=tenant_id,
        uploaded_file=file,
    )

    document_data = {
        "filename": stored_file["stored_filename"],
        "original_filename": stored_file["original_filename"],
        "file_type": file_type,
        "content_type": content_type,
        "file_size": stored_file["file_size"],
        "tenant_id": tenant_id,
        "uploaded_by": current_user.id,
        "storage_path": stored_file["file_path"],
    }

    try:
        document = document_service.create_document(document_data)

    except Exception:
        document_storage.delete_file(stored_file["file_path"])

        logger.exception("Document registration failed.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document registration failed.",
        )

    finally:
        await file.close()

    try:
        process_document.delay(
            str(document["id"]),
            tenant_id,
        )

        logger.info(
            "Document processing task queued: document_id=%s tenant_id=%s",
            document["id"],
            tenant_id,
        )

    except Exception:
        logger.exception(
            "Could not enqueue document processing task."
        )

        try:
            document_service.update_document_status(
                str(document["id"]),
                tenant_id,
                "failed",
            )
            document["status"] = "failed"

        except Exception:
            logger.exception(
                "Could not update document status after queue failure."
            )

    return document


@router.get(
    "",
    response_model=list[DocumentPublic],
    response_model_by_alias=False,
)
def list_documents(
    tenant_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
    skip: int = 0,
    limit: int = 20,
):
    """List documents in an authorized workspace."""

    try:
        return document_service.get_tenant_documents(
            tenant_id=tenant_id,
            skip=skip,
            limit=limit,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )


@router.get(
    "/{document_id}",
    response_model=DocumentPublic,
    response_model_by_alias=False,
)
def get_document(
    tenant_id: str,
    document_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    """Retrieve one document from an authorized workspace."""

    try:
        document = document_service.get_document(
            document_id=document_id,
            tenant_id=tenant_id,
        )

    except ValueError:
        document = None

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    return document


@router.post(
    "/{document_id}/versions",
    response_model=DocumentPublic,
    response_model_by_alias=False,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document_version(
    tenant_id: str,
    document_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
    file: Annotated[UploadFile, File(...)],
):
    """Upload and process a new version of an existing document."""

    previous_document = document_service.get_document(
        document_id=document_id,
        tenant_id=tenant_id,
    )

    if previous_document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    if previous_document.get("is_current", True) is not True:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A new version can only be created from the current version.",
        )

    original_filename = Path(file.filename or "").name

    if not original_filename or original_filename in {".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid filename is required.",
        )

    extension = Path(original_filename).suffix.lower()

    allowed_extensions = {
        ext.lower()
        for ext in settings.ALLOWED_DOCUMENT_EXTENSIONS
    }

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported document extension.",
        )

    file_type = extension.lstrip(".")

    if file_type != previous_document["file_type"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The new version must have the same file type as the previous version.",
        )

    max_size = settings.MAX_DOCUMENT_SIZE_MB * 1024 * 1024

    content = await file.read(max_size + 1)

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        )

    if len(content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Document exceeds the maximum allowed size.",
        )

    if not validate_file_content(file_type, content):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match its extension.",
        )

    content_type = file.content_type or "application/octet-stream"

    await file.seek(0)

    stored_file = await document_storage.save_file(
        tenant_id=tenant_id,
        uploaded_file=file,
    )

    new_document_data = {
        "filename": stored_file["stored_filename"],
        "original_filename": stored_file["original_filename"],
        "file_type": file_type,
        "content_type": content_type,
        "file_size": stored_file["file_size"],
        "tenant_id": tenant_id,
        "uploaded_by": current_user.id,
        "storage_path": stored_file["file_path"],
    }

    try:
        document = document_service.create_new_version(
            previous_document_id=document_id,
            tenant_id=tenant_id,
            new_document_data=new_document_data,
        )

    except ValueError as error:
        document_storage.delete_file(stored_file["file_path"])

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )

    except Exception:
        document_storage.delete_file(stored_file["file_path"])

        logger.exception("New document version registration failed.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="New document version registration failed.",
        )

    finally:
        await file.close()

    try:
        process_document.delay(
            str(document["id"]),
            tenant_id,
        )

        logger.info(
            "Document version processing task queued: "
            "document_id=%s version=%s tenant_id=%s",
            document["id"],
            document["version"],
            tenant_id,
        )

    except Exception:
        logger.exception(
            "Could not enqueue document version processing task."
        )

        try:
            document_service.update_document_status(
                str(document["id"]),
                tenant_id,
                "failed",
            )
            document["status"] = "failed"

        except Exception:
            logger.exception(
                "Could not mark new document version as failed."
            )

    return document


@router.get(
    "/{document_id}/versions",
    response_model=list[DocumentPublic],
    response_model_by_alias=False,
)
def list_document_versions(
    tenant_id: str,
    document_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    """Retrieve all versions of a document."""

    document = document_service.get_document(
        document_id=document_id,
        tenant_id=tenant_id,
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    return document_service.get_document_versions(
        document_id=document_id,
        tenant_id=tenant_id,
    )


@router.get(
    "/{document_id}/file",
)
def get_document_file(
    tenant_id: str,
    document_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    """Serve the stored file for inline preview (view what was uploaded)."""

    document = document_service.get_document(
        document_id=document_id,
        tenant_id=tenant_id,
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    file_path = Path(document["storage_path"]).resolve()

    if (
        not file_path.is_relative_to(document_storage.root)
        or not file_path.is_file()
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document file is no longer available.",
        )

    return FileResponse(
        file_path,
        media_type=document.get("content_type") or "application/octet-stream",
        filename=document["original_filename"],
        content_disposition_type="inline",
    )


@router.get(
    "/{document_id}/current",
    response_model=DocumentPublic,
    response_model_by_alias=False,
)
def get_current_document_version(
    tenant_id: str,
    document_id: str,
    current_user: CurrentUser,
    membership: TenantMembership,
):
    """Retrieve the current version of a logical document."""

    document = document_service.get_current_document(
        document_id=document_id,
        tenant_id=tenant_id,
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    return document
