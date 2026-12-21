
from ai_engine.retrieval.query_understanding import QueryUnderstanding


def main():
    analyzer = QueryUnderstanding()

    test_cases = [
        (
            "Est-ce que je peux suivre cette formation sans avoir "
            "des connaissances en Python ?",
            "prerequisite_check",
            "python",
            "fr",
        ),
        (
            "Résume ce document sur le machine learning",
            "summarization",
            "machine_learning",
            "fr",
        ),
        (
            "What is artificial intelligence?",
            "definition",
            "artificial_intelligence",
            "en",
        ),
        (
            "Compare MongoDB and PostgreSQL",
            "comparison",
            "database",
            "en",
        ),
        (
            "Bonjour",
            "greeting",
            "general",
            "fr",
        ),
        (
            "شنوة هو الذكاء الاصطناعي؟",
            "definition",
            "artificial_intelligence",
            "ar",
        ),
    ]

    passed = 0

    for query, expected_intent, expected_topic, expected_language in test_cases:

        result = analyzer.analyze(query)

        assert result.intent == expected_intent, (
            f"Intent mismatch: {result.intent}"
        )

        assert result.main_topic == expected_topic, (
            f"Topic mismatch: {result.main_topic}"
        )

        assert result.language == expected_language, (
            f"Language mismatch: {result.language}"
        )

        print(f"\nPASS: {query}")
        print(result.to_dict())

        passed += 1

    # Validation tests
    for invalid_query in ("", "   "):
        try:
            analyzer.analyze(invalid_query)
            raise AssertionError("Empty query should be rejected")
        except ValueError:
            print("PASS: Empty query rejected")

    print(f"\n{passed + 2}/{len(test_cases) + 2} TESTS PASSED")


if __name__ == "__main__":
    main()
