
import tempfile
from pathlib import Path

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from ai_engine.ingestion.pdf_parser import PDFParser


def create_digital_pdf(path: Path):
    """Create a PDF containing selectable text."""

    pdf = canvas.Canvas(str(path), pagesize=A4)
    pdf.setFont("Helvetica", 18)
    pdf.drawString(70, 750, "PersonaRAG Digital PDF Test")
    pdf.drawString(70, 710, "This page contains selectable text.")
    pdf.save()


def create_scanned_pdf(path: Path):
    """Create a PDF containing only an image."""

    image_path = path.with_name("scan.png")

    document = pymupdf.open()
    page = document.new_page(width=595, height=842)

    page.insert_text(
        (60, 150),
        "PersonaRAG OCR Test",
        fontsize=24,
        fontname="helv",
    )

    page.insert_text(
        (60, 200),
        "This document was scanned.",
        fontsize=18,
        fontname="helv",
    )

    pixmap = page.get_pixmap(
        dpi=200,
        colorspace=pymupdf.csRGB,
        alpha=False,
    )

    pixmap.save(str(image_path))
    document.close()

    output = pymupdf.open()
    scanned_page = output.new_page(width=595, height=842)
    scanned_page.insert_image(
        scanned_page.rect,
        filename=str(image_path),
    )
    output.save(str(path))
    output.close()

    image_path.unlink(missing_ok=True)


def create_mixed_pdf(path: Path):
    """Create one digital page and one scanned page."""

    image_path = path.with_name("mixed_scan.png")

    document = pymupdf.open()
    digital_page = document.new_page(width=595, height=842)

    digital_page.insert_text(
        (60, 150),
        "PersonaRAG DIGITAL PAGE",
        fontsize=24,
    )

    scanned_page = document.new_page(width=595, height=842)

    scanned_page.insert_text(
        (60, 150),
        "PersonaRAG SCANNED PAGE",
        fontsize=24,
    )

    pixmap = scanned_page.get_pixmap(
        dpi=200,
        colorspace=pymupdf.csRGB,
        alpha=False,
    )

    pixmap.save(str(image_path))
    document.close()

    output = pymupdf.open()
    page = output.new_page(width=595, height=842)
    page.insert_text(
        (60, 150),
        "PersonaRAG DIGITAL PAGE",
        fontsize=24,
    )

    scanned_page = output.new_page(width=595, height=842)
    scanned_page.insert_image(
        scanned_page.rect,
        filename=str(image_path),
    )

    output.save(str(path))
    output.close()

    image_path.unlink(missing_ok=True)


def main():
    print("=" * 65)
    print("PERSONARAG - REAL PDF OCR TESTS")
    print("=" * 65)

    parser = PDFParser()

    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)

        # Test 1: Digital PDF
        print("\n[1/3] Testing digital PDF...")

        digital_path = folder / "digital.pdf"
        create_digital_pdf(digital_path)

        digital_result = parser.parse(digital_path)

        assert "PersonaRAG Digital PDF Test" in digital_result.text
        assert digital_result.metadata["ocr_used"] is False
        assert digital_result.page_count == 1

        print("SUCCESS: Digital PDF extracted without OCR.")

        # Test 2: Scanned PDF
        print("\n[2/3] Testing scanned PDF...")

        scanned_path = folder / "scanned.pdf"
        create_scanned_pdf(scanned_path)

        scanned_result = parser.parse(scanned_path)

        assert "PersonaRAG OCR Test" in scanned_result.text
        assert "This document was scanned." in scanned_result.text
        assert scanned_result.metadata["ocr_used"] is True
        assert scanned_result.metadata["ocr_pages"] == [1]

        print("SUCCESS: Scanned PDF extracted with OCR.")

        # Test 3: Mixed PDF
        print("\n[3/3] Testing mixed PDF...")

        mixed_path = folder / "mixed.pdf"
        create_mixed_pdf(mixed_path)

        mixed_result = parser.parse(mixed_path)

        assert "PersonaRAG DIGITAL PAGE" in mixed_result.text
        assert "PersonaRAG SCANNED PAGE" in mixed_result.text
        assert mixed_result.metadata["ocr_used"] is True
        assert mixed_result.metadata["ocr_pages"] == [2]
        assert mixed_result.page_count == 2

        print("SUCCESS: Mixed PDF extracted correctly.")
        print("SUCCESS: OCR was used only on the scanned page.")

    print("\n" + "=" * 65)
    print("ALL REAL PDF OCR TESTS PASSED!")
    print("=" * 65)


if __name__ == "__main__":
    main()
