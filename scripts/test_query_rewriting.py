
from ai_engine.retrieval.query_rewriting import QueryRewriter


def main():
    rewriter = QueryRewriter()

    test_cases = [
        {
            "query": "Est-ce que je peux suivre cette formation sans avoir des connaissances en Python ?",
            "language": "fr",
            "topic": "python",
            "intent": "prerequisite_check",
        },
        {
            "query": "Qu'est-ce que le machine learning ?",
            "language": "fr",
            "topic": "machine_learning",
            "intent": "definition",
        },
        {
            "query": "Résume ce document sur le machine learning",
            "language": "fr",
            "topic": "machine_learning",
            "intent": "summarization",
        },
        {
            "query": "Compare MongoDB and PostgreSQL",
            "language": "en",
            "topic": "database",
            "intent": "comparison",
        },
        {
            "query": "What is artificial intelligence?",
            "language": "en",
            "topic": "artificial_intelligence",
            "intent": "definition",
        },
        {
            "query": "شنوة هو الذكاء الاصطناعي؟",
            "language": "ar",
            "topic": "artificial_intelligence",
            "intent": "definition",
        },
    ]

    passed = 0

    for case in test_cases:
        result = rewriter.rewrite(
            query=case["query"],
            language=case["language"],
            main_topic=case["topic"],
            intent=case["intent"],
        )

        assert result.original_query == case["query"]
        assert result.rewritten_query
        assert result.language == case["language"]
        assert result.main_topic == case["topic"]

        print(f"\nPASS: {case['query']}")
        print(result.to_dict())

        passed += 1

    for invalid_query in ("", "   "):
        try:
            rewriter.rewrite(invalid_query)
            raise AssertionError("Empty query should be rejected")
        except ValueError:
            print("PASS: Empty query rejected")
            passed += 1

    print(f"\n{passed}/{len(test_cases) + 2} TESTS PASSED")


if __name__ == "__main__":
    main()
