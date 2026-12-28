
from pathlib import Path

from ai_engine.ingestion.base import BaseParser
from ai_engine.ingestion.image_parser import ImageParser
from ai_engine.ingestion.pdf_parser import PDFParser
from ai_engine.ingestion.docx_parser import DOCXParser
from ai_engine.ingestion.pptx_parser import PPTXParser
from ai_engine.ingestion.txt_parser import TXTParser


class ParserFactory:
    """Select the appropriate parser based on file extension."""

    _parsers: dict[str, type[BaseParser]] = {
        ".pdf": PDFParser,
        ".docx": DOCXParser,
        ".pptx": PPTXParser,
        ".txt": TXTParser,
        ".png": ImageParser,
        ".jpg": ImageParser,
        ".jpeg": ImageParser,
        ".webp": ImageParser,
        ".gif": ImageParser,
    }

    @classmethod
    def get_parser(cls, file_path: str | Path) -> BaseParser:
        extension = Path(file_path).suffix.lower()

        parser_class = cls._parsers.get(extension)

        if parser_class is None:
            supported = ", ".join(sorted(cls._parsers.keys()))

            raise ValueError(
                f"Unsupported document format: {extension}. "
                f"Supported formats: {supported}"
            )

        return parser_class()

    @classmethod
    def supported_extensions(cls) -> tuple[str, ...]:
        return tuple(sorted(cls._parsers.keys()))

    @classmethod
    def parse(cls, file_path: str | Path):
        parser = cls.get_parser(file_path)
        return parser.parse(file_path)
