
from ai_engine.generation.prompt_templates import (
    PromptTemplates,
    PromptTemplateError,
)


def test_system_prompt():
    prompt = PromptTemplates.build_system_prompt()
    assert "PersonaRAG" in prompt


def test_rag_prompt():
    prompt = PromptTemplates.build_rag_prompt(
        question="How does multi-tenancy work?",
        document_context="Each tenant has isolated data.",
        professional_profile="System administrator",
        conversation_history="Previous question about security.",
    )

    assert "How does multi-tenancy work?" in prompt
    assert "Each tenant has isolated data." in prompt
    assert "System administrator" in prompt
    assert "Previous question about security." in prompt


def test_default_values():
    prompt = PromptTemplates.build_rag_prompt(
        question="What is RAG?",
        document_context="RAG retrieves relevant documents.",
    )

    assert "Not provided" in prompt
    assert "No previous conversation" in prompt


def test_empty_question():
    try:
        PromptTemplates.build_rag_prompt(
            question=" ",
            document_context="Some context",
        )
        raise AssertionError("Empty question should be rejected.")
    except PromptTemplateError:
        pass


def test_empty_context():
    try:
        PromptTemplates.build_rag_prompt(
            question="What is RAG?",
            document_context=" ",
        )
        raise AssertionError("Empty context should be rejected.")
    except PromptTemplateError:
        pass


def test_insufficient_information_prompt():
    prompt = PromptTemplates.build_insufficient_information_prompt(
        question="What is the company's annual revenue?",
        document_context="No relevant information found.",
    )

    assert "annual revenue" in prompt
    assert "No relevant information found." in prompt


def test_empty_insufficient_context():
    prompt = PromptTemplates.build_insufficient_information_prompt(
        question="What is RAG?",
    )

    assert "No relevant documents found." in prompt


if __name__ == "__main__":
    tests = [
        test_system_prompt,
        test_rag_prompt,
        test_default_values,
        test_empty_question,
        test_empty_context,
        test_insufficient_information_prompt,
        test_empty_insufficient_context,
    ]

    passed = 0

    for test in tests:
        try:
            test()
            print(f"[PASS] {test.__name__}")
            passed += 1
        except Exception as exc:
            print(f"[FAIL] {test.__name__}: {exc}")

    print(f"\nRESULT: {passed}/{len(tests)} tests passed")

    if passed != len(tests):
        raise SystemExit(1)
