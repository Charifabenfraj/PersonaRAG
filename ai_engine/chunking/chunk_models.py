from dataclasses import dataclass, field
from typing import Any


@dataclass
class Chunk:
    """Represents one text chunk and its source metadata."""

    chunk_id: str
    index: int
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def character_count(self) -> int:
        return len(self.text)

