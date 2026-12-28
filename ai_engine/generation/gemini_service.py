
"""
Gemini generation service for PersonaRAG.

Provides a reusable interface to Google's Gemini API.
"""

import time
from typing import Any

from google import genai
from google.genai import types

from backend.app.core.config import settings


class GeminiGenerationError(Exception):
    """Raised when Gemini generation fails."""


# HTTP statuses worth retrying (transient capacity / infra errors).
_TRANSIENT_STATUSES = {500, 502, 503, 504, 429}


def _status_code(exc: Exception) -> int | None:
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    text = str(exc)
    for candidate in (503, 502, 500, 504, 429, 404):
        if str(candidate) in text:
            return candidate
    return None


def _is_transient(exc: Exception) -> bool:
    code = _status_code(exc)
    if code not in _TRANSIENT_STATUSES:
        return False
    # A quota 429 never heals in seconds: skip local retries for it.
    if code == 429:
        text = str(exc).lower()
        return not ("quota" in text or "resource_exhausted" in text)
    return True


def _build_client(api_key: str) -> genai.Client:
    """Client with short retry backoff (avoids multi-minute hangs)."""
    try:
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(
                    attempts=2,
                    initial_delay=1.0,
                    max_delay=5.0,
                )
            ),
        )
    except Exception:
        return genai.Client(api_key=api_key)


class GeminiService:
    """Handles text generation through the Gemini API."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        client: Any | None = None,
        fallback_model: str | None = None,
        max_attempts: int = 3,
    ):
        self.api_key = api_key or settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL
        if fallback_model is None:
            # None -> use the configured fallback; "" disables it.
            fallback_model = getattr(settings, "GEMINI_FALLBACK_MODEL", None)
        self.fallback_model = fallback_model or None
        self.max_attempts = max_attempts

        if client is not None:
            self.client = client
        else:
            if not self.api_key:
                raise ValueError("GEMINI_API_KEY is not configured.")

            self.client = _build_client(self.api_key)

    def _try_model(
        self,
        model: str,
        contents: Any,
        system_instruction: str | None,
        temperature: float,
        max_output_tokens: int,
    ) -> str:
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )

        last_error: Exception | None = None

        for attempt in range(self.max_attempts):
            try:
                response = self.client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                )

                generated_text = response.text

                if not generated_text:
                    last_error = GeminiGenerationError(
                        "Gemini returned an empty response."
                    )
                else:
                    return generated_text.strip()

            except GeminiGenerationError as exc:
                last_error = exc

            except Exception as exc:
                if not _is_transient(exc):
                    raise GeminiGenerationError(
                        f"Gemini generation failed: {type(exc).__name__}: {exc}"
                    ) from exc
                last_error = exc

            # Backoff before the next attempt (1s, 2s, ... capped at 5s).
            if attempt < self.max_attempts - 1:
                time.sleep(min(2**attempt, 5))

        raise GeminiGenerationError(
            f"Gemini generation failed on {model}: {last_error}"
        ) from last_error

    def generate(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
    ) -> str:
        """
        Generate text using Gemini.

        Retries transient errors with backoff, then falls back to a
        secondary model when the primary one keeps failing.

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

        try:
            return self._try_model(
                self.model,
                prompt,
                system_instruction,
                temperature,
                max_output_tokens,
            )
        except GeminiGenerationError as primary_error:
            if (
                not self.fallback_model
                or self.fallback_model == self.model
            ):
                raise

            try:
                return self._try_model(
                    self.fallback_model,
                    prompt,
                    system_instruction,
                    temperature,
                    max_output_tokens,
                )
            except GeminiGenerationError:
                raise primary_error from None

    def generate_multimodal(
        self,
        parts: list,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
    ) -> str:
        """
        Generate text from mixed content (e.g. image bytes + prompt).

        Uses the same retry/backoff and fallback-model logic as generate().
        """

        if not parts:
            raise ValueError("Parts cannot be empty.")

        if not 0 <= temperature <= 2:
            raise ValueError("Temperature must be between 0 and 2.")

        if max_output_tokens <= 0:
            raise ValueError("max_output_tokens must be positive.")

        try:
            return self._try_model(
                self.model,
                parts,
                system_instruction,
                temperature,
                max_output_tokens,
            )
        except GeminiGenerationError as primary_error:
            if (
                not self.fallback_model
                or self.fallback_model == self.model
            ):
                raise

            try:
                return self._try_model(
                    self.fallback_model,
                    parts,
                    system_instruction,
                    temperature,
                    max_output_tokens,
                )
            except GeminiGenerationError:
                raise primary_error from None
