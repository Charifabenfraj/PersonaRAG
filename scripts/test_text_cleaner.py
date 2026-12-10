
from ai_engine.cleaning.text_cleaner import TextCleaner


def test_unicode_normalization():
    text = "Cafe\u0301"

    cleaned = TextCleaner.clean(text)

    assert cleaned == "Café"
    print("SUCCESS: Unicode normalization")


def test_french_text_preservation():
    text = "Bonjour ! Les données sont analysées avec précision."

    cleaned = TextCleaner.clean(text)

    assert "Bonjour" in cleaned
    assert "données" in cleaned
    assert "précision" in cleaned
    print("SUCCESS: French characters preserved")


def test_english_text_preservation():
    text = "Hello! This document contains useful information."

    cleaned = TextCleaner.clean(text)

    assert "Hello!" in cleaned
    assert "information." in cleaned
    print("SUCCESS: English text preserved")


def test_arabic_text_preservation():
    text = "مرحبا، هذا مستند لمعالجة البيانات."

    cleaned = TextCleaner.clean(text)

    assert "مرحبا" in cleaned
    assert "البيانات" in cleaned
    print("SUCCESS: Arabic text preserved")


def test_whitespace_normalization():
    text = "Hello     world!\t\tThis   is a test."

    cleaned = TextCleaner.clean(text)

    assert cleaned == "Hello world! This is a test."
    print("SUCCESS: Whitespace normalized")


def test_line_endings_normalization():
    text = "First line\r\nSecond line\rThird line"

    cleaned = TextCleaner.clean(text)

    assert cleaned == "First line\nSecond line\nThird line"
    print("SUCCESS: Line endings normalized")


def test_paragraph_preservation():
    text = (
        "First paragraph.\n\n"
        "Second paragraph.\n\n"
        "Third paragraph."
    )

    cleaned = TextCleaner.clean(text)

    assert cleaned.count("\n\n") == 2
    assert "First paragraph." in cleaned
    assert "Second paragraph." in cleaned
    assert "Third paragraph." in cleaned
    print("SUCCESS: Paragraph structure preserved")


def test_excessive_blank_lines():
    text = "First paragraph.\n\n\n\nSecond paragraph."

    cleaned = TextCleaner.clean(text)

    assert cleaned == "First paragraph.\n\nSecond paragraph."
    print("SUCCESS: Excessive blank lines removed")


def test_control_characters_removal():
    text = "Hello\x00world\x07test"

    cleaned = TextCleaner.clean(text)

    assert cleaned == "Helloworldtest"
    print("SUCCESS: Control characters removed")


def test_replacement_character_removal():
    text = "Hello\uFFFDworld"

    cleaned = TextCleaner.clean(text)

    assert cleaned == "Helloworld"
    print("SUCCESS: Replacement characters removed")


def test_empty_text():
    assert TextCleaner.clean("") == ""
    assert TextCleaner.clean("   ") == ""
    print("SUCCESS: Empty text handled")


def test_original_text_unchanged():
    original = "Hello     world!\n\n\nSecond paragraph."

    TextCleaner.clean(original)

    assert original == "Hello     world!\n\n\nSecond paragraph."
    print("SUCCESS: Original text remains unchanged")


def test_invalid_input():
    try:
        TextCleaner.clean(None)
    except TypeError:
        print("SUCCESS: Invalid input rejected")
    else:
        raise AssertionError("TextCleaner should reject non-string input.")


def main():
    print("=" * 60)
    print("PERSONARAG - TEXT CLEANER TESTS")
    print("=" * 60)

    tests = [
        test_unicode_normalization,
        test_french_text_preservation,
        test_english_text_preservation,
        test_arabic_text_preservation,
        test_whitespace_normalization,
        test_line_endings_normalization,
        test_paragraph_preservation,
        test_excessive_blank_lines,
        test_control_characters_removal,
        test_replacement_character_removal,
        test_empty_text,
        test_original_text_unchanged,
        test_invalid_input,
    ]

    for test in tests:
        test()

    print("\n" + "=" * 60)
    print("ALL TEXT CLEANER TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    main()
