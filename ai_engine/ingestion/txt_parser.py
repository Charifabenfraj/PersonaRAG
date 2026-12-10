
from pathlib import Path

from ai_engine.ingestion.base import (
    BaseParser,
    ParsedDocument,
    ParsedPage,
)


class TXTParser(BaseParser):
    """Read plain-text documents."""

    supported_extensions = (".txt",)

    ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")

    def parse(self, file_path: str | Path) -> ParsedDocument:
        path = self.validate_file(file_path)

        content = None
        detected_encoding = None

        for encoding in self.ENCODINGS:
            try:
                content = path.read_text(encoding=encoding)
                detected_encoding = encoding
                break
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise ValueError(
                    f"Unable to read TXT file: {path.name}"
                ) from exc

        if content is None:
            raise ValueError(
                f"Unsupported text encoding: {path.name}"
            )

        content = content.strip()

        if not content:
            raise ValueError(
                "The TXT document is empty."
            )

        return ParsedDocument(
            filename=path.name,
            file_type="txt",
            text=content,
            pages=[
                ParsedPage(
                    number=1,
                    text=content,
                )
            ],
            metadata={
                "encoding": detected_encoding,
                "file_size_bytes": path.stat().st_size,
            },
        )
