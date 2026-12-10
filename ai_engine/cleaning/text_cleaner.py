
import re
import unicodedata


class TextCleaner:
    """
    Clean and normalize extracted document text.

    The original extracted text must remain unchanged.
    This class produces a separate cleaned version.
    """

    @staticmethod
    def normalize_unicode(text: str) -> str:
        """Normalize Unicode while preserving multilingual characters."""
        return unicodedata.normalize("NFKC", text)

    @staticmethod
    def remove_control_characters(text: str) -> str:
        """
        Remove unwanted control characters.

        Preserve:
        - Newlines
        - Carriage returns
        - Tabs
        """
        return "".join(
            char
            for char in text
            if unicodedata.category(char) != "Cc"
            or char in "\n\r\t"
        )

    @staticmethod
    def normalize_line_endings(text: str) -> str:
        """Convert Windows and old Mac line endings to Unix format."""
        return text.replace("\r\n", "\n").replace("\r", "\n")

    @staticmethod
    def normalize_whitespace(text: str) -> str:
        """
        Normalize spaces and tabs without destroying paragraphs.
        """
        lines = []

        for line in text.split("\n"):
            # Replace consecutive spaces and tabs with one space.
            cleaned_line = re.sub(r"[^\S\n]+", " ", line)

            # Remove spaces at the beginning and end of each line.
            lines.append(cleaned_line.strip())

        text = "\n".join(lines)

        # Limit excessive blank lines to two consecutive newlines.
        text = re.sub(r"\n{3,}", "\n\n", text)

        return text.strip()

    @staticmethod
    def remove_replacement_characters(text: str) -> str:
        """
        Remove Unicode replacement characters.

        These characters usually indicate decoding problems.
        """
        return text.replace("\uFFFD", "")

    @staticmethod
    def clean(text: str) -> str:
        """
        Apply the complete text-cleaning pipeline.

        The input string is never modified in place.
        """
        if not isinstance(text, str):
            raise TypeError("TextCleaner expects a string.")

        if not text:
            return ""

        cleaned_text = text

        # 1. Unicode normalization.
        cleaned_text = TextCleaner.normalize_unicode(
            cleaned_text
        )

        # 2. Normalize line endings.
        cleaned_text = TextCleaner.normalize_line_endings(
            cleaned_text
        )

        # 3. Remove unwanted control characters.
        cleaned_text = TextCleaner.remove_control_characters(
            cleaned_text
        )

        # 4. Remove replacement characters.
        cleaned_text = TextCleaner.remove_replacement_characters(
            cleaned_text
        )

        # 5. Normalize whitespace and paragraphs.
        cleaned_text = TextCleaner.normalize_whitespace(
            cleaned_text
        )

        return cleaned_text
