
from pathlib import Path

from docx import Document
from docx.opc.exceptions import PackageNotFoundError

from ai_engine.ingestion.base import (
    BaseParser,
    ParsedDocument,
    ParsedPage,
)


class DOCXParser(BaseParser):
    """Extract paragraphs, tables, and metadata from DOCX documents."""

    supported_extensions = (".docx",)

    def parse(self, file_path: str | Path) -> ParsedDocument:
        path = self.validate_file(file_path)

        try:
            document = Document(str(path))

            content_blocks = []

            # Preserve the order of paragraphs and tables.
            from docx.table import Table
            from docx.text.paragraph import Paragraph
            from docx.oxml.text.paragraph import CT_P
            from docx.oxml.table import CT_Tbl

            for element in document.element.body.iterchildren():

                if isinstance(element, CT_P):
                    paragraph = Paragraph(element, document)
                    text = paragraph.text.strip()

                    if text:
                        content_blocks.append(text)

                elif isinstance(element, CT_Tbl):
                    table = Table(element, document)
                    rows = []

                    for row in table.rows:
                        cells = [
                            cell.text.strip().replace("\n", " ")
                            for cell in row.cells
                        ]

                        rows.append(" | ".join(cells))

                    if rows:
                        content_blocks.append(
                            "\n".join(rows)
                        )

            full_text = "\n\n".join(content_blocks)

            if not full_text.strip():
                raise ValueError(
                    "No extractable text found in DOCX document."
                )

            properties = document.core_properties

            metadata = {
                "title": properties.title,
                "author": properties.author,
                "subject": properties.subject,
                "created": (
                    properties.created.isoformat()
                    if properties.created else None
                ),
                "modified": (
                    properties.modified.isoformat()
                    if properties.modified else None
                ),
            }

            metadata = {
                key: value
                for key, value in metadata.items()
                if value is not None
            }

            return ParsedDocument(
                filename=path.name,
                file_type="docx",
                text=full_text,
                pages=[
                    ParsedPage(
                        number=1,
                        text=full_text,
                    )
                ],
                metadata=metadata,
            )

        except PackageNotFoundError as exc:
            raise ValueError(
                f"Invalid or corrupted DOCX file: {path.name}"
            ) from exc

        except OSError as exc:
            raise ValueError(
                f"Unable to read DOCX file: {path.name}"
            ) from exc
