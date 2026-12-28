
"""
Prompt templates for PersonaRAG.

Centralizes instructions used by the personalized RAG assistant.
"""

from typing import Any


class PromptTemplateError(ValueError):
    """Raised when a prompt template receives invalid input."""


class PromptTemplates:
    """Builds structured prompts for PersonaRAG generation."""

    SYSTEM_PROMPT = """
You are PersonaRAG, a professional and personalized AI assistant.

Your responsibilities:
- Answer clearly, accurately, and professionally.
- Use the user's professional profile when it is provided.
- Ground factual answers in the supplied document context.
- Never invent facts, document contents, page numbers, or citations.
- Clearly distinguish documented information from general explanations.
- If the documents do not contain enough information, say so explicitly.
- Answer in the same language as the user's question unless requested otherwise.
- Respect the user's requested level of technical detail.
""".strip()

    RAG_PROMPT = """
USER PROFESSIONAL PROFILE:
{professional_profile}

CONVERSATION HISTORY:
{conversation_history}

DOCUMENT CONTEXT:
{document_context}

USER QUESTION:
{question}

INSTRUCTIONS:
1. Answer the question using the document context.
2. Use the professional profile to adapt explanations and vocabulary.
3. Use conversation history only to understand references and continuity.
4. Do not invent information that is absent from the documents.
5. Do not include citation markers, page numbers, document names,
   or source references anywhere in your answer.
6. If the context is insufficient, clearly explain what information is missing.
7. Provide a structured and useful answer.

ANSWER:
""".strip()

    INSUFFICIENT_INFORMATION_PROMPT = """
The available document context does not contain enough information
to answer the user's question reliably.

Explain politely that the available documents do not contain enough
information to answer the question reliably.
If possible, mention what information is missing.
Do not invent an answer or fabricate citations.

USER QUESTION:
{question}

AVAILABLE DOCUMENT CONTEXT:
{document_context}

RESPONSE:
""".strip()

    @staticmethod
    def _validate_text(value: str, field_name: str) -> str:
        if not isinstance(value, str):
            raise PromptTemplateError(
                f"{field_name} must be a string."
            )

        return value.strip()

    @classmethod
    def build_system_prompt(cls) -> str:
        return cls.SYSTEM_PROMPT

    @classmethod
    def build_rag_prompt(
        cls,
        question: str,
        document_context: str,
        professional_profile: str = "Not provided",
        conversation_history: str = "No previous conversation",
    ) -> str:
        question = cls._validate_text(question, "question")
        document_context = cls._validate_text(
            document_context, "document_context"
        )

        if not question:
            raise PromptTemplateError("Question cannot be empty.")

        if not document_context:
            raise PromptTemplateError("Document context cannot be empty.")

        professional_profile = cls._validate_text(
            professional_profile, "professional_profile"
        )
        conversation_history = cls._validate_text(
            conversation_history, "conversation_history"
        )

        return cls.RAG_PROMPT.format(
            question=question,
            document_context=document_context,
            professional_profile=professional_profile or "Not provided",
            conversation_history=(
                conversation_history or "No previous conversation"
            ),
        )

    @classmethod
    def build_insufficient_information_prompt(
        cls,
        question: str,
        document_context: str = "",
    ) -> str:
        question = cls._validate_text(question, "question")
        document_context = cls._validate_text(
            document_context, "document_context"
        )

        if not question:
            raise PromptTemplateError("Question cannot be empty.")

        return cls.INSUFFICIENT_INFORMATION_PROMPT.format(
            question=question,
            document_context=document_context or "No relevant documents found.",
        )
