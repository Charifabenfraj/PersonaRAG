
"""
Gemini generation service for PersonaRAG.

Provides a reusable interface to Google's Gemini API.
"""

from typing import Any

from google import genai
from google.genai import types

from backend.app.core.config import settings


class GeminiGenerationError(Exception):
    """Raised when Gemini generation fails."""


class GeminiService:
    """Handles text generation through the Gemini API."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        client: Any | None = None,
    ):
        self.api_key = api_key or settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL

        if client is not None:
            self.client = client
        else:
            if not self.api_key:
                raise ValueError("GEMINI_API_KEY is not configured.")

            self.client = genai.Client(api_key=self.api_key)

    def generate(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
    ) -> str:
        """
        Generate text using Gemini.

        Args:
            prompt: User or application prompt.
            system_instruction: Optional system-level instruction.
            temperature: Controls generation randomness.
            max_output_tokens: Maximum generated tokens.

        Returns:
            Generated text.
        """

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        if not 0 <= temperature <= 2:
            raise ValueError("Temperature must be between 0 and 2.")

        if max_output_tokens <= 0:
            raise ValueError("max_output_tokens must be positive.")

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )

        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=config,
            )

            generated_text = response.text

            if not generated_text:
                raise GeminiGenerationError(
                    "Gemini returned an empty response."
                )

            return generated_text.strip()

        except GeminiGenerationError:
            raise

        except Exception as exc:
            raise GeminiGenerationError(
                f"Gemini generation failed: {type(exc).__name__}: {exc}"
            ) from exc
