
from ai_engine.ingestion.base import ParsedDocument, ParsedPage
from ai_engine.profiling.text_profiler import TextProfiler


def create_document(
    text: str,
    pages: list[ParsedPage] | None = None,
) -> ParsedDocument:
    return ParsedDocument(
        filename="test_document.txt",
        file_type="txt",
        text=text,
        pages=pages if pages is not None else [
            ParsedPage(number=1, text=text)
        ],
    )


def test_french_language_detection():
    text = (
        "Bonjour, ce document présente un projet de traitement "
        "automatique des documents. Nous analysons les données "
        "pour améliorer la qualité des résultats."
    )

    profile = TextProfiler().profile(create_document(text))

    assert profile.language == "fr"
    assert profile.language_confidence > 0.5


def test_english_language_detection():
    text = (
        "Hello, this document describes a document processing "
        "project. We analyze the extracted information to improve "
        "the quality of the results."
    )

    profile = TextProfiler().profile(create_document(text))

    assert profile.language == "en"
    assert profile.language_confidence > 0.5


def test_arabic_language_detection():
    text = (
        "مرحبا، هذه وثيقة تقدم مشروعا لمعالجة المستندات "
        "وتحليل البيانات وتحسين جودة النتائج."
    )

    profile = TextProfiler().profile(create_document(text))

    assert profile.language == "ar"
    assert profile.language_confidence > 0.5


def test_short_text_language_is_unknown():
    profile = TextProfiler().profile(
        create_document("Hello world")
    )

    assert profile.language == "unknown"
    assert profile.language_confidence == 0.0


def test_empty_document():
    profile = TextProfiler().profile(
        create_document("")
    )

    assert profile.word_count == 0
    assert profile.character_count == 0
    assert profile.quality_score == 0.0
    assert "empty_document" in profile.quality_issues


def test_text_statistics():
    text = (
        "PersonaRAG processes documents.\n\n"
        "It extracts useful information for retrieval."
    )

    profile = TextProfiler().profile(create_document(text))

    assert profile.character_count == len(text)
    assert profile.word_count == 9
    assert profile.unique_word_count == 9
    assert profile.paragraph_count == 2
    assert profile.sentence_count == 2
    assert profile.line_count == 3
    assert profile.page_count == 1


def test_multiple_pages():
    page_one = "This is the first page of the document."
    page_two = "This is the second page of the document."

    document = create_document(
        f"{page_one}\n\n{page_two}",
        pages=[
            ParsedPage(number=1, text=page_one),
            ParsedPage(number=2, text=page_two),
        ],
    )

    profile = TextProfiler().profile(document)

    assert profile.page_count == 2
    assert profile.empty_page_count == 0
    assert len(profile.pages) == 2
    assert profile.pages[0].word_count == 8
    assert profile.pages[1].word_count == 8


def test_empty_page_detection():
    document = create_document(
        "This page contains enough text for analysis.",
        pages=[
            ParsedPage(number=1, text="This page contains enough text for analysis."),
            ParsedPage(number=2, text=""),
        ],
    )

    profile = TextProfiler().profile(document)

    assert profile.page_count == 2
    assert profile.empty_page_count == 1
    assert profile.pages[1].is_empty is True


def test_replacement_character_detection():
    text = (
        "This document contains a replacement character "
        "that may indicate an extraction problem: \uFFFD"
    )

    profile = TextProfiler().profile(create_document(text))

    assert profile.replacement_character_count == 1
    assert "replacement_characters_detected" in profile.quality_issues


def test_profile_serialization():
    text = (
        "This document contains enough words to generate "
        "a meaningful profile and test serialization correctly."
    )

    profile = TextProfiler().profile(create_document(text))
    result = profile.to_dict()

    assert isinstance(result, dict)
    assert result["filename"] == "test_document.txt"
    assert isinstance(result["pages"], list)
    assert "quality_score" in result
    assert "language_confidence" in result


if __name__ == "__main__":
    tests = [
        test_french_language_detection,
        test_english_language_detection,
        test_arabic_language_detection,
        test_short_text_language_is_unknown,
        test_empty_document,
        test_text_statistics,
        test_multiple_pages,
        test_empty_page_detection,
        test_replacement_character_detection,
        test_profile_serialization,
    ]

    for test in tests:
        test()
        print(f"SUCCESS: {test.__name__}")

    print("\nALL TEXT PROFILING TESTS PASSED!")


