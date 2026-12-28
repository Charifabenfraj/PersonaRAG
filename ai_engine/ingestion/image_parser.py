
"""
Image parser: OCR extraction through Gemini vision.

Large images are downscaled in memory before being sent so the payload
stays within the Gemini inline request limit. Calls go through GeminiService
so OCR benefits from retry/backoff and the fallback model.
"""

import io
from pathlib import Path

from google.genai import types as genai_types

from ai_engine.generation.gemini_service import GeminiService
from ai_engine.ingestion.base import (
    BaseParser,
    ParsedDocument,
    ParsedPage,
)
from backend.app.core.config import settings


IMAGE_MIME_TYPES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


class ImageParser(BaseParser):
    """Extract text from images using Gemini vision (OCR)."""

    supported_extensions = tuple(IMAGE_MIME_TYPES)

    MAX_PAYLOAD_BYTES = 4 * 1024 * 1024
    MAX_EDGE_PX = 3000

    PROMPT = (
        "Extract all text visible in this image, faithfully and in the "
        "original language. Preserve the structure (headings, lists, "
        "labels, tables) as plain text. If the image contains no readable "
        "text, describe its content briefly instead. Do not invent or add "
        "anything that is not in the image."
    )

    def parse(self, file_path: str | Path) -> ParsedDocument:
        path = self.validate_file(file_path)

        if not settings.GEMINI_API_KEY:
            raise ValueError(
                "GEMINI_API_KEY is required to read image documents."
            )

        mime_type = IMAGE_MIME_TYPES[path.suffix.lower()]
        payload = self._prepare_payload(path, mime_type)

        service = GeminiService()

        # Errors propagate as-is so Celery can retry transient failures
        # (GeminiService already handles retry/backoff and fallback model).
        text = service.generate_multimodal(
            parts=[
                genai_types.Part.from_bytes(
                    data=payload,
                    mime_type=mime_type,
                ),
                self.PROMPT,
            ],
            max_output_tokens=4096,
        )

        return ParsedDocument(
            filename=path.name,
            file_type=path.suffix.lstrip("."),
            text=text,
            pages=[
                ParsedPage(
                    number=1,
                    text=text,
                )
            ],
            metadata={
                "ocr_engine": "gemini",
                "ocr_model": service.model,
                "file_size_bytes": path.stat().st_size,
            },
        )

    def _prepare_payload(self, path: Path, mime_type: str) -> bytes:
        """Return image bytes, downscaled when they exceed the size cap."""
        data = path.read_bytes()

        if len(data) <= self.MAX_PAYLOAD_BYTES:
            return data

        try:
            from PIL import Image

            with Image.open(io.BytesIO(data)) as image:
                image.thumbnail((self.MAX_EDGE_PX, self.MAX_EDGE_PX))
                buffer = io.BytesIO()

                if mime_type == "image/png":
                    image.save(buffer, format="PNG", optimize=True)
                elif mime_type == "image/jpeg":
                    image.convert("RGB").save(
                        buffer, format="JPEG", quality=85
                    )
                else:
                    return data

                resized = buffer.getvalue()
                return resized if len(resized) < len(data) else data
        except Exception:  # noqa: BLE001
            return data
