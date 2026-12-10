
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ParsedPage:
    """Represents one extracted page, slide, or text section."""

    number: int
    text: str


@dataclass
class ParsedDocument:
    """Standard output shared by all document parsers."""

    filename: str
    file_type: str
    text: str
    pages: list[ParsedPage] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def page_count(self) -> int:
        return len(self.pages)


class BaseParser(ABC):
    """Common interface for all document parsers."""

    supported_extensions: tuple[str, ...] = ()

    @abstractmethod
    def parse(self, file_path: str | Path) -> ParsedDocument:
        """Extract content from a document."""
        raise NotImplementedError

    def validate_file(self, file_path: str | Path) -> Path:
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        if not path.is_file():
            raise ValueError(f"Path is not a file: {path}")

        extension = path.suffix.lower()

        if extension not in self.supported_extensions:
            raise ValueError(
                f"Unsupported file extension: {extension}"
            )

        return path
