
from pathlib import Path

from pptx import Presentation
from pptx.exc import PackageNotFoundError

from ai_engine.ingestion.base import (
    BaseParser,
    ParsedDocument,
    ParsedPage,
)


class PPTXParser(BaseParser):
    """Extract text and metadata from PowerPoint presentations."""

    supported_extensions = (".pptx",)

    def parse(self, file_path: str | Path) -> ParsedDocument:
        path = self.validate_file(file_path)

        try:
            presentation = Presentation(str(path))

            pages = []
            extracted_text = []

            for slide_number, slide in enumerate(
                presentation.slides,
                start=1,
            ):
                slide_parts = []

                for shape in slide.shapes:
                    if shape.has_text_frame:
                        text = shape.text.strip()

                        if text:
                            slide_parts.append(text)

                    if shape.has_table:
                        for row in shape.table.rows:
                            cells = [
                                cell.text.strip().replace("\n", " ")
                                for cell in row.cells
                            ]

                            slide_parts.append(" | ".join(cells))

                slide_text = "\n".join(slide_parts).strip()

                pages.append(
                    ParsedPage(
                        number=slide_number,
                        text=slide_text,
                    )
                )

                if slide_text:
                    extracted_text.append(
                        f"[Slide {slide_number}]\n{slide_text}"
                    )

            full_text = "\n\n".join(extracted_text)

            if not full_text.strip():
                raise ValueError(
                    "No extractable text found in PPTX presentation."
                )

            properties = presentation.core_properties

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
                "total_slides": len(presentation.slides),
            }

            metadata = {
                key: value
                for key, value in metadata.items()
                if value is not None
            }

            return ParsedDocument(
                filename=path.name,
                file_type="pptx",
                text=full_text,
                pages=pages,
                metadata=metadata,
            )

        except PackageNotFoundError as exc:
            raise ValueError(
                f"Invalid or corrupted PPTX file: {path.name}"
            ) from exc

        except OSError as exc:
            raise ValueError(
                f"Unable to read PPTX file: {path.name}"
            ) from exc
