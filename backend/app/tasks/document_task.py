
from pathlib import Path

from celery import Task

from ai_engine.cleaning.text_cleaner import TextCleaner
from ai_engine.ingestion import ParserFactory
from ai_engine.ingestion.base import ParsedDocument, ParsedPage
from ai_engine.profiling.text_profiler import TextProfiler

from backend.app.core.celery_app import celery_app
from backend.app.core.config import settings
from backend.app.repositories.document_content_repository import (
    DocumentContentRepository,
)
from backend.app.services.document_service import DocumentService
from backend.app.services.indexing_service import IndexingService


@celery_app.task(
    bind=True,
    name="personarag.process_document",
    max_retries=3,
    default_retry_delay=60,
)
def process_document(
    self: Task,
    document_id: str,
    tenant_id: str,
):
    """
    Extract, clean, profile, chunk, and index document content.

    Original and cleaned content remain separate.
    Chunk metadata is stored in MongoDB.
    Embeddings are indexed in Qdrant.
    All document access is tenant-scoped.
    """

    document_service = DocumentService()
    content_repository = DocumentContentRepository()

    try:
        # 1. Retrieve the document using tenant-scoped access.
        document = document_service.get_document(
            document_id,
            tenant_id,
        )

        if document is None:
            return {
                "status": "error",
                "message": "Document not found for this tenant.",
            }

        # 2. Verify the stored file path.
        storage_root = Path(
            settings.DOCUMENT_STORAGE_ROOT
        ).resolve()

        file_path = Path(
            document["storage_path"]
        ).resolve()

        tenant_directory = (
            storage_root / tenant_id
        ).resolve()

        if not tenant_directory.is_relative_to(storage_root):
            raise ValueError(
                "Invalid tenant storage directory."
            )

        if not file_path.is_relative_to(tenant_directory):
            raise ValueError(
                "Document file is outside the tenant storage directory."
            )

        if not file_path.is_file():
            raise FileNotFoundError(
                f"Stored document file not found: {file_path}"
            )

        # 3. Update document status to processing.
        document_service.update_document_status(
            document_id,
            tenant_id,
            "processing",
        )

        # 4. Extract original document content.
        parsed_document = ParserFactory.parse(file_path)

        original_text = parsed_document.text or ""

        if not original_text.strip():
            raise ValueError(
                "No text could be extracted from the document."
            )

        # 5. Clean the complete text.
        cleaned_text = TextCleaner.clean(original_text)

        if not cleaned_text.strip():
            raise ValueError(
                "No usable text remains after cleaning."
            )

        # 6. Clean each extracted page independently.
        cleaned_pages = [
            {
                "number": page.number,
                "text": TextCleaner.clean(page.text or ""),
            }
            for page in parsed_document.pages
        ]

        # 7. Build a ParsedDocument using actual ParsedPage objects.
        cleaned_document = ParsedDocument(
            filename=parsed_document.filename,
            file_type=parsed_document.file_type,
            text=cleaned_text,
            pages=[
                ParsedPage(
                    number=page["number"],
                    text=page["text"],
                )
                for page in cleaned_pages
            ],
            metadata=parsed_document.metadata,
        )

        # 8. Generate the text profile from cleaned content.
        text_profile = TextProfiler().profile(
            cleaned_document
        )

        # 9. Save original, cleaned, and profiling data in MongoDB.
        content_repository.save_content(
            document_id=document_id,
            tenant_id=tenant_id,
            content_data={
                "text": original_text,
                "pages": [
                    {
                        "number": page.number,
                        "text": page.text,
                    }
                    for page in parsed_document.pages
                ],
                "cleaned_text": cleaned_text,
                "cleaned_pages": cleaned_pages,
                "metadata": parsed_document.metadata,
                "page_count": parsed_document.page_count,
                "profile": text_profile.to_dict(),
            },
        )

        # 10. Generate chunks, store them in MongoDB,
        # and index their embeddings in Qdrant.
        indexing_result = IndexingService().index_document(
            document_id=document_id,
            tenant_id=tenant_id,
            strategy="recursive",
        )

        # 11. Update document metadata.
        document_service.update_document_metadata(
            document_id,
            tenant_id,
            {
                "page_count": parsed_document.page_count,
            },
        )

        # 12. Mark document as processed only after successful indexing.
        document_service.update_document_status(
            document_id,
            tenant_id,
            "processed",
        )

        return {
            "status": "success",
            "document_id": document_id,
            "tenant_id": tenant_id,
            "file_type": parsed_document.file_type,
            "page_count": parsed_document.page_count,
            "language": text_profile.language,
            "word_count": text_profile.word_count,
            "quality_score": text_profile.quality_score,
            "original_text_length": len(original_text),
            "cleaned_text_length": len(cleaned_text),
            "indexing": indexing_result,
            "message": (
                "Document extracted, cleaned, profiled, "
                "chunked, and indexed successfully."
            ),
        }

    except (
        ValueError,
        FileNotFoundError,
        AttributeError,
        TypeError,
        KeyError,
    ):
        # These errors are not expected to be fixed by retrying.
        try:
            document_service.update_document_status(
                document_id,
                tenant_id,
                "failed",
            )
        except Exception:
            pass

        raise

    except Exception as exc:
        # Retry potentially transient errors.
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)

        # All retry attempts have been exhausted.
        try:
            document_service.update_document_status(
                document_id,
                tenant_id,
                "failed",
            )
        except Exception:
            pass

        raise
