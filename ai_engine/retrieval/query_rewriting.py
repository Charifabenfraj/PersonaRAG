
import re
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class QueryRewritingResult:
    """Result of query rewriting."""

    original_query: str
    rewritten_query: str
    alternative_queries: list[str]
    language: str
    main_topic: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class QueryRewriter:
    """
    Rewrite user queries to improve document retrieval.

    Version 1:
    - Rule-based rewriting
    - No external LLM
    - Preserves the original query
    """

    REWRITING_RULES = {
        "fr": {
            "prerequisite": [
                (r"\bsans connaître\b", "sans connaissances préalables en"),
                (r"\bsans avoir des connaissances en\b", "sans prérequis en"),
                (r"\bje peux suivre\b", "conditions pour suivre"),
                (r"\bconnaître\b", "maîtriser"),
            ],
            "definition": [
                (r"\bc'est quoi\b", "définition de"),
                (r"\bqu'est-ce que\b", "définition de"),
                (r"\bqu'est ce que\b", "définition de"),
            ],
            "summary": [
                (r"\brésume\b", "résumé de"),
                (r"\brésumer\b", "résumé de"),
                (r"\bfais un résumé de\b", "synthèse de"),
            ],
            "comparison": [
                (r"\bcompare\b", "comparaison entre"),
                (r"\bcomparer\b", "comparaison entre"),
                (r"\bdifférence entre\b", "différences et comparaison entre"),
            ],
        },

        "en": {
            "prerequisite": [
                (r"\bwithout knowing\b", "without prior knowledge of"),
                (r"\bwithout having knowledge of\b", "without prerequisites in"),
                (r"\bcan i follow\b", "requirements to follow"),
            ],
            "definition": [
                (r"\bwhat is\b", "definition of"),
                (r"\bdefine\b", "definition of"),
            ],
            "summary": [
                (r"\bsummarize\b", "summary of"),
                (r"\bsummarise\b", "summary of"),
            ],
            "comparison": [
                (r"\bcompare\b", "comparison between"),
                (r"\bdifference between\b", "differences and comparison between"),
            ],
        },

        "ar": {
            "prerequisite": [
                ("بدون معرفة", "المعارف المسبقة المطلوبة في"),
                ("بدون", "المتطلبات الأساسية"),
            ],
            "definition": [
                ("شنوة هو", "تعريف"),
                ("شنوة هي", "تعريف"),
                ("ما هو", "تعريف"),
                ("ما هي", "تعريف"),
            ],
            "summary": [
                ("لخص", "ملخص"),
                ("تلخيص", "ملخص"),
            ],
            "comparison": [
                ("قارن", "مقارنة بين"),
                ("الفرق بين", "الفروقات بين"),
            ],
        },
    }

    def rewrite(
        self,
        query: str,
        language: str = "unknown",
        main_topic: str = "general",
        intent: str = "general_question",
    ) -> QueryRewritingResult:
        """Generate a rewritten query and alternative search queries."""

        if not isinstance(query, str):
            raise ValueError("Query must be a string")

        original_query = query.strip()

        if not original_query:
            raise ValueError("Query cannot be empty")

        normalized = self._normalize(original_query)

        if language == "unknown":
            language = self._detect_language(normalized)

        rewritten = self._apply_rules(
            normalized,
            language,
            intent,
        )

        rewritten = self._clean(rewritten)

        if not rewritten:
            rewritten = normalized

        alternatives = self._generate_alternatives(
            normalized,
            rewritten,
            main_topic,
            language,
        )

        return QueryRewritingResult(
            original_query=original_query,
            rewritten_query=rewritten,
            alternative_queries=alternatives,
            language=language,
            main_topic=main_topic,
        )

    @staticmethod
    def _normalize(text: str) -> str:
        text = text.lower().strip()
        text = re.sub(r"\s+", " ", text)
        return text

    @staticmethod
    def _clean(text: str) -> str:
        text = re.sub(r"\s+", " ", text)
        return text.strip(" .?!،؛")

    def _detect_language(self, query: str) -> str:
        if re.search(r"[\u0600-\u06FF]", query):
            return "ar"

        french_words = [
            "bonjour", "comment", "pourquoi",
            "formation", "sans", "résumé",
            "définition", "prérequis",
        ]

        english_words = [
            "what", "why", "how", "without",
            "training", "summary", "definition",
        ]

        fr_score = sum(word in query for word in french_words)
        en_score = sum(word in query for word in english_words)

        if fr_score > en_score:
            return "fr"

        if en_score > fr_score:
            return "en"

        return "unknown"

    def _apply_rules(
        self,
        query: str,
        language: str,
        intent: str,
    ) -> str:
        language_rules = self.REWRITING_RULES.get(language, {})

        intent_rules = {
            "prerequisite_check": "prerequisite",
            "definition": "definition",
            "summarization": "summary",
            "comparison": "comparison",
        }

        rule_category = intent_rules.get(intent)

        if not rule_category:
            return query

        rules = language_rules.get(rule_category, [])

        rewritten = query

        for pattern, replacement in rules:
            rewritten = re.sub(
                pattern,
                replacement,
                rewritten,
                flags=re.IGNORECASE,
            )

        return rewritten

    def _generate_alternatives(
        self,
        original: str,
        rewritten: str,
        main_topic: str,
        language: str,
    ) -> list[str]:
        """Generate additional retrieval queries."""

        alternatives = []

        if rewritten != original:
            alternatives.append(original)

        if main_topic != "general":
            if language == "fr":
                topic_query = f"{main_topic.replace('_', ' ')} {rewritten}"
            elif language == "en":
                topic_query = f"{main_topic.replace('_', ' ')} {rewritten}"
            elif language == "ar":
                topic_query = rewritten
            else:
                topic_query = rewritten

            if topic_query not in alternatives and topic_query != rewritten:
                alternatives.append(topic_query)

        # Remove duplicates and empty queries.
        unique_alternatives = []

        for item in alternatives:
            item = self._clean(item)

            if item and item != rewritten and item not in unique_alternatives:
                unique_alternatives.append(item)

        return unique_alternatives
