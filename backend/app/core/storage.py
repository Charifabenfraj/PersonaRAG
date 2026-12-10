
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status

from backend.app.core.config import settings


class DocumentStorage:

    def __init__(self):
        self.root = Path(settings.DOCUMENT_STORAGE_ROOT).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def get_tenant_directory(self, tenant_id: str) -> Path:
        if not tenant_id or not tenant_id.strip():
            raise ValueError("Invalid tenant ID.")

        tenant_directory = (self.root / tenant_id).resolve()

        if not tenant_directory.is_relative_to(self.root):
            raise ValueError("Invalid tenant storage path.")

        tenant_directory.mkdir(parents=True, exist_ok=True)

        return tenant_directory

    async def save_file(
        self,
        tenant_id: str,
        uploaded_file: UploadFile
    ) -> dict:

        original_filename = Path(uploaded_file.filename or "").name

        if not original_filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A valid filename is required."
            )

        extension = Path(original_filename).suffix.lower()

        if extension not in settings.ALLOWED_DOCUMENT_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported document extension."
            )

        max_size = settings.MAX_DOCUMENT_SIZE_MB * 1024 * 1024

        tenant_directory = self.get_tenant_directory(tenant_id)

        stored_filename = f"{uuid4().hex}{extension}"
        file_path = tenant_directory / stored_filename

        file_size = 0

        try:
            with file_path.open("xb") as destination:
                while True:
                    chunk = await uploaded_file.read(1024 * 1024)

                    if not chunk:
                        break

                    file_size += len(chunk)

                    if file_size > max_size:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="Document exceeds the maximum allowed size."
                        )

                    destination.write(chunk)

        except Exception:
            file_path.unlink(missing_ok=True)
            raise

        finally:
            await uploaded_file.close()

        return {
            "original_filename": original_filename,
            "stored_filename": stored_filename,
            "file_path": str(file_path),
            "file_size": file_size,
            "file_extension": extension
        }

    def delete_file(self, file_path: str) -> bool:
        target = Path(file_path).resolve()

        if not target.is_relative_to(self.root):
            raise ValueError("File is outside the document storage directory.")

        if target.is_file():
            target.unlink()
            return True

        return False


document_storage = DocumentStorage()
