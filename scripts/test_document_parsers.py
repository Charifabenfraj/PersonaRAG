
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from docx import Document
from pptx import Presentation
from pptx.util import Inches

from ai_engine.ingestion.parser_factory import ParserFactory
from ai_engine.ingestion.txt_parser import TXTParser
from ai_engine.ingestion.docx_parser import DOCXParser
from ai_engine.ingestion.pptx_parser import PPTXParser
from ai_engine.ingestion.pdf_parser import PDFParser


def test_txt_parser(temp_dir):
    print("\n[1/6] Testing TXT parser...")

    path = temp_dir / "sample.txt"
    path.write_text(
        "PersonaRAG document parsing test.",
        encoding="utf-8",
    )

    result = TXTParser().parse(path)

    assert result.file_type == "txt"
    assert "PersonaRAG" in result.text
    assert result.page_count == 1
    assert result.pages[0].number == 1

    print("SUCCESS: TXT extraction works!")


def test_docx_parser(temp_dir):
    print("\n[2/6] Testing DOCX parser...")

    path = temp_dir / "sample.docx"

    document = Document()
    document.add_paragraph("PersonaRAG DOCX test.")
    document.add_paragraph("Document ingestion pipeline.")

    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Value"

    document.save(path)

    result = DOCXParser().parse(path)

    assert result.file_type == "docx"
    assert "PersonaRAG DOCX test." in result.text
    assert "Document ingestion pipeline." in result.text
    assert "Name" in result.text
    assert "Value" in result.text

    print("SUCCESS: DOCX paragraphs and tables extracted!")


def test_pptx_parser(temp_dir):
    print("\n[3/6] Testing PPTX parser...")

    path = temp_dir / "sample.pptx"

    presentation = Presentation()
    slide = presentation.slides.add_slide(
        presentation.slide_layouts[6]
    )

    textbox = slide.shapes.add_textbox(
        Inches(1),
        Inches(1),
        Inches(6),
        Inches(1),
    )

    textbox.text = "PersonaRAG PPTX test."

    presentation.save(path)

    result = PPTXParser().parse(path)

    assert result.file_type == "pptx"
    assert "PersonaRAG PPTX test." in result.text
    assert result.page_count == 1
    assert result.pages[0].number == 1

    print("SUCCESS: PPTX slide extraction works!")


def test_pdf_parser():
    print("\n[4/6] Testing PDF parser...")

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "sample.pdf"
        path.write_bytes(b"%PDF-1.4 test")

        mock_page = MagicMock()
        mock_page.extract_text.return_value = (
            "PersonaRAG PDF extraction test."
        )

        mock_reader = MagicMock()
        mock_reader.is_encrypted = False
        mock_reader.pages = [mock_page, mock_page]
        mock_reader.metadata = None

        with patch(
            "ai_engine.ingestion.pdf_parser.PdfReader",
            return_value=mock_reader,
        ):
            result = PDFParser().parse(path)

        assert result.file_type == "pdf"
        assert "PersonaRAG PDF extraction test." in result.text
        assert result.page_count == 2
        assert result.pages[0].number == 1
        assert result.pages[1].number == 2

    print("SUCCESS: PDF extraction and page numbering work!")


def test_parser_factory(temp_dir):
    print("\n[5/6] Testing ParserFactory...")

    expected = {
        "sample.pdf": PDFParser,
        "sample.docx": DOCXParser,
        "sample.pptx": PPTXParser,
        "sample.txt": TXTParser,
    }

    for filename, parser_class in expected.items():
        parser = ParserFactory.get_parser(filename)
        assert isinstance(parser, parser_class)

    assert len(ParserFactory.supported_extensions()) == 4

    print("SUCCESS: Automatic parser selection works!")


def test_invalid_files(temp_dir):
    print("\n[6/6] Testing invalid files...")

    invalid_txt = temp_dir / "empty.txt"
    invalid_txt.write_text("", encoding="utf-8")

    try:
        TXTParser().parse(invalid_txt)
        raise AssertionError("Empty TXT should be rejected!")
    except ValueError:
        pass

    try:
        ParserFactory.get_parser("sample.xlsx")
        raise AssertionError("Unsupported format should be rejected!")
    except ValueError:
        pass

    missing_file = temp_dir / "missing.txt"

    try:
        TXTParser().parse(missing_file)
        raise AssertionError("Missing file should be rejected!")
    except FileNotFoundError:
        pass

    print("SUCCESS: Invalid files are rejected!")


def main():
    print("=" * 60)
    print("PERSONARAG - DOCUMENT PARSERS TEST")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as directory:
        temp_dir = Path(directory)

        test_txt_parser(temp_dir)
        test_docx_parser(temp_dir)
        test_pptx_parser(temp_dir)
        test_pdf_parser()
        test_parser_factory(temp_dir)
        test_invalid_files(temp_dir)

    print("\n" + "=" * 60)
    print("ALL DOCUMENT PARSER TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    main()
