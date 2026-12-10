
import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

from langdetect import DetectorFactory, LangDetectException, detect_langs

from ai_engine.ingestion.base import ParsedDocument


# Make language detection reproducible.
DetectorFactory.seed = 0


@dataclass
class PageProfile:
    """Statistics for one document page."""

    page_number: int
    character_count: int
    word_count: int
    paragraph_count: int
    is_empty: bool


@dataclass
class TextProfile:
    """Complete text analysis report for a document."""

    filename: str
    language: str
    language_confidence: float
    character_count: int
    character_count_no_spaces: int
    word_count: int
    unique_word_count: int
    lexical_diversity: float
    sentence_count: int
    paragraph_count: int
    line_count: int
    average_word_length: float
    average_words_per_sentence: float
    page_count: int
    empty_page_count: int
    replacement_character_count: int
    suspicious_character_ratio: float
    quality_score: float
    quality_issues: list[str] = field(default_factory=list)
    pages: list[PageProfile] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert the profile into a MongoDB-friendly dictionary."""
        return asdict(self)


class TextProfiler:
    """Analyze extracted document text before RAG processing."""

    MIN_LANGUAGE_TEXT_LENGTH = 30
    MIN_QUALITY_TEXT_LENGTH = 100

    @staticmethod
    def _normalize_for_analysis(text: str) -> str:
        """Normalize Unicode without modifying the original document."""
        return unicodedata.normalize("NFKC", text)

    @staticmethod
    def _extract_words(text: str) -> list[str]:
        """Extract Unicode words, including Arabic and accented letters."""
        return re.findall(r"[^\W_]+", text.lower(), flags=re.UNICODE)

    @staticmethod
    def _count_sentences(text: str) -> int:
        """Estimate sentence count across common punctuation systems."""
        sentences = re.split(r"[.!?؟。！？]+", text)
        return sum(1 for sentence in sentences if sentence.strip())

    @staticmethod
    def _count_paragraphs(text: str) -> int:
        """Count non-empty paragraphs."""
        return sum(
            1
            for paragraph in re.split(r"\n\s*\n", text.strip())
            if paragraph.strip()
        )

    @staticmethod
    def _profile_pages(document: ParsedDocument) -> list[PageProfile]:
        """Calculate statistics independently for each page."""
        profiles = []

        for page in document.pages:
            page_text = page.text or ""
            words = TextProfiler._extract_words(page_text)

            profiles.append(
                PageProfile(
                    page_number=page.number,
                    character_count=len(page_text),
                    word_count=len(words),
                    paragraph_count=TextProfiler._count_paragraphs(
                        page_text
                    ),
                    is_empty=not page_text.strip(),
                )
            )

        return profiles

    @staticmethod
    def _detect_language(text: str) -> tuple[str, float]:
        """Detect the most likely language and its confidence."""
        if len(text.strip()) < TextProfiler.MIN_LANGUAGE_TEXT_LENGTH:
            return "unknown", 0.0

        try:
            predictions = detect_langs(text)

            if not predictions:
                return "unknown", 0.0

            best_prediction = predictions[0]

            return (
                best_prediction.lang,
                round(float(best_prediction.prob), 4),
            )

        except LangDetectException:
            return "unknown", 0.0

    @staticmethod
    def _calculate_quality(
        text: str,
        word_count: int,
        replacement_count: int,
    ) -> tuple[float, list[str], float]:
        """Estimate extraction quality using transparent heuristics."""
        issues = []
        score = 100.0

        if not text.strip():
            return 0.0, ["empty_document"], 0.0

        if len(text.strip()) < TextProfiler.MIN_QUALITY_TEXT_LENGTH:
            issues.append("very_short_text")
            score -= 20

        if word_count == 0:
            issues.append("no_words_detected")
            score -= 40

        if replacement_count > 0:
            issues.append("replacement_characters_detected")
            score -= min(30, replacement_count * 2)

        suspicious_count = sum(
            1
            for char in text
            if unicodedata.category(char) == "Co"
            or (
                unicodedata.category(char) == "Cc"
                and char not in "\n\r\t"
            )
        )

        suspicious_ratio = suspicious_count / max(len(text), 1)

        if suspicious_ratio > 0.01:
            issues.append("suspicious_characters_detected")
            score -= min(30, suspicious_ratio * 100)

        if word_count >= 20:
            words = TextProfiler._extract_words(text)
            frequencies = Counter(words)
            repeated_ratio = (
                sum(count for count in frequencies.values() if count > 10)
                / max(word_count, 1)
            )

            if repeated_ratio > 0.5:
                issues.append("highly_repetitive_text")
                score -= 20

        return (
            round(max(0.0, min(100.0, score)), 2),
            issues,
            round(suspicious_ratio, 4),
        )

    def profile(self, document: ParsedDocument) -> TextProfile:
        """Generate a complete profile for a parsed document."""
        original_text = document.text or ""
        text = self._normalize_for_analysis(original_text)

        words = self._extract_words(text)
        word_count = len(words)
        unique_word_count = len(set(words))

        character_count = len(text)
        character_count_no_spaces = len(
            re.sub(r"\s", "", text)
        )

        average_word_length = (
            sum(len(word) for word in words) / word_count
            if word_count
            else 0.0
        )

        sentence_count = self._count_sentences(text)
        paragraph_count = self._count_paragraphs(text)
        line_count = (
            len(text.splitlines())
            if text
            else 0
        )

        lexical_diversity = (
            unique_word_count / word_count
            if word_count
            else 0.0
        )

        average_words_per_sentence = (
            word_count / sentence_count
            if sentence_count
            else 0.0
        )

        replacement_count = text.count("\uFFFD")

        quality_score, quality_issues, suspicious_ratio = (
            self._calculate_quality(
                text,
                word_count,
                replacement_count,
            )
        )

        page_profiles = self._profile_pages(document)

        empty_page_count = sum(
            1 for page in page_profiles if page.is_empty
        )

        language, language_confidence = self._detect_language(text)

        return TextProfile(
            filename=document.filename,
            language=language,
            language_confidence=language_confidence,
            character_count=character_count,
            character_count_no_spaces=character_count_no_spaces,
            word_count=word_count,
            unique_word_count=unique_word_count,
            lexical_diversity=round(lexical_diversity, 4),
            sentence_count=sentence_count,
            paragraph_count=paragraph_count,
            line_count=line_count,
            average_word_length=round(average_word_length, 2),
            average_words_per_sentence=round(
                average_words_per_sentence,
                2,
            ),
            page_count=document.page_count,
            empty_page_count=empty_page_count,
            replacement_character_count=replacement_count,
            suspicious_character_ratio=suspicious_ratio,
            quality_score=quality_score,
            quality_issues=quality_issues,
            pages=page_profiles,
        )
