
from io import BytesIO
from zipfile import BadZipFile, ZipFile


def validate_file_content(file_type: str, content: bytes) -> bool:
    """Validate a document using its actual content."""

    if not content:
        return False

    if file_type == "pdf":
        return content.startswith(b"%PDF-")

    if file_type == "txt":
        try:
            content.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False

    if file_type in {"docx", "pptx"}:
        try:
            with ZipFile(BytesIO(content)) as archive:
                names = set(archive.namelist())

                if file_type == "docx":
                    return "word/document.xml" in names

                if file_type == "pptx":
                    return "ppt/presentation.xml" in names

        except (BadZipFile, OSError):
            return False

    return False
