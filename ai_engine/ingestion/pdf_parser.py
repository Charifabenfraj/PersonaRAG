
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from ai_engine.ingestion.base import (
    BaseParser,
    ParsedDocument,
    ParsedPage,
)


class PDFParser(BaseParser):
    """Extract text and metadata from digital and scanned PDF files."""

    supported_extensions = (".pdf",)

    OCR_LANGUAGES = "eng+fra+ara"
    OCR_DPI = 300

    # Pages with less text than this threshold are candidates for OCR.
    MIN_TEXT_LENGTH = 20

    def _extract_ocr_text(self, pdf_document, page_index: int) -> str:
        """Convert one PDF page into an image and recognize its text."""

        page = pdf_document.load_page(page_index)

        pixmap = page.get_pixmap(
            dpi=self.OCR_DPI,
            colorspace=pymupdf.csRGB,
            alpha=False,
        )

        image = Image.frombytes(
            "RGB",
            (pixmap.width, pixmap.height),
            pixmap.samples,
        )

        text = pytesseract.image_to_string(
            image,
            lang=self.OCR_LANGUAGES,
            config="--psm 3",
        )

        return text.strip()

    def parse(self, file_path: str | Path) -> ParsedDocument:
        path = self.validate_file(file_path)

        pdf_document = None

        try:
            reader = PdfReader(str(path), strict=False)

            if reader.is_encrypted:
                try:
                    result = reader.decrypt("")

                    if result == 0:
                        raise ValueError(
                            "Password-protected PDF files are not supported."
                        )

                except Exception as exc:
                    raise ValueError(
                        "Unable to decrypt the PDF document."
                    ) from exc

            pages = []
            extracted_text = []
            ocr_pages = []

            for page_index, pdf_page in enumerate(
                reader.pages
            ):
                page_number = page_index + 1

                page_text = (
                    pdf_page.extract_text() or ""
                ).strip()

                # Use OCR when the page contains little or no text.
                if len(page_text) < self.MIN_TEXT_LENGTH:

                    # Open the PDF with PyMuPDF only when OCR is needed.
                    if pdf_document is None:
                        pdf_document = pymupdf.open(str(path))

                    ocr_text = self._extract_ocr_text(
                        pdf_document,
                        page_index,
                    )

                    # Keep OCR output when it provides more text.
                    if len(ocr_text) > len(page_text):
                        page_text = ocr_text

                    if ocr_text:
                        ocr_pages.append(page_number)

                pages.append(
                    ParsedPage(
                        number=page_number,
                        text=page_text,
                    )
                )

                if page_text:
                    extracted_text.append(page_text)

            full_text = "\n\n".join(extracted_text)

            if not full_text.strip():
                raise ValueError(
                    "No text could be extracted from PDF, "
                    "even after OCR."
                )

            metadata = {}
            pdf_metadata = reader.metadata

            if pdf_metadata:
                metadata = {
                    "title": pdf_metadata.title,
                    "author": pdf_metadata.author,
                    "subject": pdf_metadata.subject,
                    "creator": pdf_metadata.creator,
                    "producer": pdf_metadata.producer,
                }

                metadata = {
                    key: value
                    for key, value in metadata.items()
                    if value is not None
                }

            metadata.update({
                "total_pages": len(pages),
                "ocr_used": bool(ocr_pages),
                "ocr_pages": ocr_pages,
                "ocr_languages": self.OCR_LANGUAGES,
            })

            return ParsedDocument(
                filename=path.name,
                file_type="pdf",
                text=full_text,
                pages=pages,
                metadata=metadata,
            )

        except PdfReadError as exc:
            raise ValueError(
                f"Invalid or corrupted PDF file: {path.name}"
            ) from exc

        except (OSError, EOFError) as exc:
            raise ValueError(
                f"Unable to read PDF file: {path.name}"
            ) from exc

        finally:
            if pdf_document is not None:
                pdf_document.close()
