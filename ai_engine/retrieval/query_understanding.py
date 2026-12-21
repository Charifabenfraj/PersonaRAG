
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class QueryUnderstandingResult:
    """Structured representation of an analyzed user query."""

    original_query: str
    normalized_query: str
    intent: str
    main_topic: str
    entities: list[str] = field(default_factory=list)
    expected_answer_type: str = "informational"
    language: str = "unknown"
    search_required: bool = True
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class QueryUnderstanding:
    """
    Analyze user queries before retrieval.

    Version 1: deterministic rule-based query understanding.
    No external LLM required.
    """

    INTENT_PATTERNS = {
        "greeting": [
            r"\bbonjour\b",
            r"\bsalut\b",
            r"\bhello\b",
            r"\bhi\b",
            r"\bbonsoir\b",
            r"\bgood morning\b",
            r"\bgood evening\b",
            r"\bمرحبا\b",
            r"\bسلام\b",
        ],

        "summarization": [
            r"\brésume\b",
            r"\brésumer\b",
            r"\brésumé\b",
            r"\bsummary\b",
            r"\bsummarize\b",
            r"\bsynthèse\b",
            r"\bfaire un résumé\b",
            r"\bلخص\b",
            r"\bتلخيص\b",
        ],

        "comparison": [
            r"\bcompare\b",
            r"\bcomparer\b",
            r"\bcomparaison\b",
            r"\bdifférence entre\b",
            r"\bcomparez\b",
            r"\bversus\b",
            r"\bvs\b",
            r"\bقارن\b",
            r"\bالفرق بين\b",
        ],

        "prerequisite_check": [
            r"\bprérequis\b",
            r"\bpré requis\b",
            r"\bconditions d'accès\b",
            r"\bconditions d'admission\b",
            r"\bsans avoir\b",
            r"\bwithout\b",
            r"\bprerequisites?\b",
            r"\bمتطلبات\b",
        ],

        "definition": [
            r"\bqu'est-ce que\b",
            r"\bqu'est ce que\b",
            r"\bwhat is\b",
            r"\bdefine\b",
            r"\bdéfinition\b",
            r"\bexplain\b",
            r"\bشنوة\s+هو\b",
            r"\bشنوة\s+هي\b",
            r"\bما\s+هو\b",
            r"\bما\s+هي\b",
            r"\bما معنى\b",
        ],

        "factual_question": [
            r"\bqui\b",
            r"\bquand\b",
            r"\boù\b",
            r"\bcombien\b",
            r"\bquel\b",
            r"\bquelle\b",
            r"\bcomment\b",
            r"\bwhy\b",
            r"\bwhen\b",
            r"\bwhere\b",
            r"\bwho\b",
            r"\bhow\b",
            r"\bمتى\b",
            r"\bأين\b",
            r"\bكيف\b",
            r"\bكم\b",
        ],
    }

    ANSWER_TYPES = {
        "greeting": "conversational",
        "summarization": "summary",
        "comparison": "comparison",
        "prerequisite_check": "yes_no_with_explanation",
        "definition": "definition_with_explanation",
        "factual_question": "informational",
        "general_question": "informational",
    }

    DOMAIN_KEYWORDS = {
        "python": [
            "python",
            "django",
            "flask",
            "pandas",
        ],

        "programming": [
            "programmation",
            "programming",
            "code",
            "coding",
            "algorithm",
            "algorithme",
            "برمجة",
        ],

        "machine_learning": [
            "machine learning",
            "apprentissage automatique",
            "classification",
            "régression",
            "regression",
            "تعلم الآلة",
            "تعلم الالة",
        ],

        "deep_learning": [
            "deep learning",
            "apprentissage profond",
            "neural network",
            "réseau de neurones",
            "cnn",
            "التعلم العميق",
        ],

        "artificial_intelligence": [
            "intelligence artificielle",
            "artificial intelligence",
            "ia",
            "ai",
            "llm",
            "rag",
            "الذكاء الاصطناعي",
            "الذكاء الإصطناعي",
        ],

        "database": [
            "database",
            "base de données",
            "mongodb",
            "postgresql",
            "sql",
            "qdrant",
            "قاعدة بيانات",
        ],

        "cloud": [
            "cloud",
            "aws",
            "azure",
            "google cloud",
            "kubernetes",
            "الحوسبة السحابية",
        ],

        "business_intelligence": [
            "power bi",
            "business intelligence",
            "tableau de bord",
            "dashboard",
            "dax",
            "ذكاء الأعمال",
        ],
    }

    def analyze(self, query: str) -> QueryUnderstandingResult:
        """Analyze a user query and return structured information."""

        if not isinstance(query, str):
            raise ValueError("Query must be a string")

        original_query = query.strip()

        if not original_query:
            raise ValueError("Query cannot be empty")

        normalized_query = self._normalize(original_query)

        language = self._detect_language(normalized_query)

        intent, confidence = self._detect_intent(
            normalized_query
        )

        entities = self._extract_entities(original_query)

        main_topic = self._detect_main_topic(
            normalized_query
        )

        expected_answer_type = self.ANSWER_TYPES.get(
            intent,
            "informational",
        )

        search_required = intent != "greeting"

        return QueryUnderstandingResult(
            original_query=original_query,
            normalized_query=normalized_query,
            intent=intent,
            main_topic=main_topic,
            entities=entities,
            expected_answer_type=expected_answer_type,
            language=language,
            search_required=search_required,
            confidence=confidence,
        )

    @staticmethod
    def _normalize(text: str) -> str:
        """Normalize text for deterministic matching."""

        text = unicodedata.normalize("NFKC", text)

        text = text.lower().strip()

        text = re.sub(r"\s+", " ", text)

        return text

    def _detect_language(self, query: str) -> str:
        """Detect French, English or Arabic."""

        if re.search(r"[\u0600-\u06FF]", query):
            return "ar"

        french_indicators = [
            "bonjour",
            "pourquoi",
            "comment",
            "est-ce",
            "quels",
            "quelle",
            "qu'est",
            "avec",
            "sans",
            "formation",
            "document",
            "résumé",
            "résume",
            "prérequis",
            "apprentissage",
            "intelligence artificielle",
        ]

        english_indicators = [
            "hello",
            "what",
            "why",
            "how",
            "when",
            "where",
            "which",
            "without",
            "with",
            "training",
            "summary",
            "summarize",
            "machine learning",
            "artificial intelligence",
            " and ",
        ]

        french_score = sum(
            indicator in query
            for indicator in french_indicators
        )

        english_score = sum(
            indicator in query
            for indicator in english_indicators
        )

        if french_score > english_score:
            return "fr"

        if english_score > french_score:
            return "en"

        return "unknown"

    def _detect_intent(
        self,
        query: str,
    ) -> tuple[str, float]:
        """Identify the most relevant query intent."""

        for intent, patterns in self.INTENT_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, query):
                    return intent, 0.90

        return "general_question", 0.50

    def _extract_entities(self, query: str) -> list[str]:
        """
        Extract technical entities using known vocabulary.

        This is rule-based extraction, not general-purpose NER.
        """

        normalized = self._normalize(query)

        entities = []

        for keywords in self.DOMAIN_KEYWORDS.values():
            for keyword in keywords:
                pattern = (
                    r"(?<!\w)"
                    + re.escape(keyword)
                    + r"(?!\w)"
                )

                if re.search(pattern, normalized):
                    if keyword not in entities:
                        entities.append(keyword)

        # Extract acronyms such as CNN, SQL, API or RAG.
        acronyms = re.findall(
            r"\b[A-Z]{2,}\b",
            query,
        )

        for acronym in acronyms:
            normalized_acronym = acronym.lower()

            if normalized_acronym not in entities:
                entities.append(normalized_acronym)

        return entities

    def _detect_main_topic(self, query: str) -> str:
        """Identify the main technical topic."""

        for topic, keywords in self.DOMAIN_KEYWORDS.items():
            for keyword in keywords:
                pattern = (
                    r"(?<!\w)"
                    + re.escape(keyword)
                    + r"(?!\w)"
                )

                if re.search(pattern, query):
                    return topic

        return "general"
