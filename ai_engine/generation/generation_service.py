"""
Generation service for PersonaRAG.

Coordinates retrieval, prompt construction, Gemini generation,
professional profile personalization, citations and conversation history.
"""

from typing import Any, Dict, List, Optional

from ai_engine.generation.prompt_templates import PromptTemplates
from ai_engine.retrieval.retrieval_pipeline import RetrievalPipeline


class GenerationService:
    """Generates document-grounded answers using the RAG pipeline."""

    def __init__(
        self,
        retrieval_pipeline: Optional[RetrievalPipeline] = None,
        gemini_service: Any = None,
        prompt_templates: Optional[PromptTemplates] = None,
        professional_profile_service: Any = None,
        conversation_service: Any = None,
    ):
        self.retrieval_pipeline = retrieval_pipeline
        self.gemini_service = gemini_service
        self.prompt_templates = prompt_templates or PromptTemplates()
        self.professional_profile_service = professional_profile_service
        self.conversation_service = conversation_service

    @staticmethod
    def _format_professional_profile(profile: Optional[dict]) -> str:
        """Convert the MongoDB profile dictionary into prompt-ready text."""

        if not profile:
            return "Not provided"

        fields = [
            ("Job title", profile.get("job_title")),
            ("Professional domain", profile.get("domain")),
            ("Years of experience", profile.get("experience_years")),
            ("Skills", ", ".join(profile.get("skills") or [])),
            ("Biography", profile.get("bio")),
            ("Professional goals", "; ".join(profile.get("goals") or [])),
        ]

        lines = [
            f"{label}: {value}"
            for label, value in fields
            if value is not None and value != ""
        ]

        return "\n".join(lines) if lines else "Not provided"

    def _get_professional_profile(
        self,
        user_id: str,
        tenant_id: str,
        professional_profile: Optional[str] = None,
    ) -> str:
        """
        Load the authenticated user's profile in the current tenant.

        professional_profile is retained for backward compatibility with
        callers that already provide profile text.
        """

        if professional_profile:
            return professional_profile

        if self.professional_profile_service is None:
            return "Not provided"

        profile = self.professional_profile_service.get_profile(
            user_id=user_id,
            tenant_id=tenant_id,
        )

        return self._format_professional_profile(profile)

    def _get_conversation_history(
        self,
        conversation_id: Optional[str],
        user_id: str,
        tenant_id: str,
    ) -> str:
        """Load the latest messages from an owned conversation."""

        if not conversation_id or self.conversation_service is None:
            return "No previous conversation"

        conversation = self.conversation_service.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=tenant_id,
        )

        if not conversation:
            return "No previous conversation"

        messages = conversation.get("messages", [])
        history_parts = []

        for message in messages:
            if isinstance(message, dict):
                role = message.get("role", "user")
                content = message.get("content", "")
            else:
                role = getattr(message, "role", "user")
                content = getattr(message, "content", "")

            if content:
                history_parts.append(f"{str(role).upper()}: {content}")

        return "\n".join(history_parts[-6:]) or "No previous conversation"

    def _store_conversation_messages(
        self,
        conversation_id: Optional[str],
        user_id: str,
        tenant_id: str,
        user_question: str,
        assistant_answer: str,
    ) -> None:
        """Store both messages in the specified conversation."""

        if not conversation_id:
            return

        if self.conversation_service is None:
            raise ValueError("Conversation service is not configured.")

        self.conversation_service.add_message(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=tenant_id,
            message_data={
                "role": "user",
                "content": user_question,
            },
        )

        self.conversation_service.add_message(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=tenant_id,
            message_data={
                "role": "assistant",
                "content": assistant_answer,
            },
        )

    def generate_answer(
        self,
        question: str,
        tenant_id: str,
        user_id: str,
        conversation_id: Optional[str] = None,
        professional_profile: Optional[str] = None,
        max_context_tokens: int = 3000,
        include_citations: bool = True,
    ) -> Dict[str, Any]:
        """Retrieve relevant documents and generate a grounded answer."""

        if self.retrieval_pipeline is None:
            raise ValueError("Retrieval pipeline not configured.")

        if self.gemini_service is None:
            raise ValueError("Gemini service not configured.")

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        # 1. Retrieve document context.
        pipeline_result = self.retrieval_pipeline.run(
            query=question,
            tenant_id=tenant_id,
            max_context_tokens=max_context_tokens,
        )

        context_dict = pipeline_result.get("context") or {}
        context = context_dict.get("context") or ""
        reranked_chunks = pipeline_result.get("reranked_chunks") or []
        sources = context_dict.get("sources") or []

        has_sufficient_context = bool(
            context.strip() and reranked_chunks
        )

        system_instruction = self.prompt_templates.build_system_prompt()

        # 2. Handle insufficient information.
        if not has_sufficient_context:
            insufficient_prompt = (
                self.prompt_templates.build_insufficient_information_prompt(
                    question=question,
                    document_context=context or "No relevant documents found.",
                )
            )

            answer = self.gemini_service.generate(
                prompt=insufficient_prompt,
                system_instruction=system_instruction,
            )

            self._store_conversation_messages(
                conversation_id=conversation_id,
                user_id=user_id,
                tenant_id=tenant_id,
                user_question=question,
                assistant_answer=answer,
            )

            return {
                "answer": answer,
                "citations": [],
                "status": "insufficient_information",
                "context": context,
            }

        # 3. Load profile and conversation history.
        profile_text = self._get_professional_profile(
            user_id=user_id,
            tenant_id=tenant_id,
            professional_profile=professional_profile,
        )

        conversation_history = self._get_conversation_history(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=tenant_id,
        )

        # 4. Build the RAG prompt and generate the answer.
        rag_prompt = self.prompt_templates.build_rag_prompt(
            question=question,
            document_context=context,
            professional_profile=profile_text,
            conversation_history=conversation_history,
        )

        answer = self.gemini_service.generate(
            prompt=rag_prompt,
            system_instruction=system_instruction,
        )

        # 5. Build citations exclusively from retrieved source metadata.
        citations: List[Dict[str, Any]] = []

        if include_citations:
            seen_pairs = set()

            for source in sources:
                if not isinstance(source, dict):
                    continue

                document_id = source.get("document_id")
                chunk_id = source.get("chunk_id")

                if not document_id and not chunk_id:
                    continue

                pair_key = (str(document_id or ""), str(chunk_id or ""))

                if pair_key in seen_pairs:
                    continue

                seen_pairs.add(pair_key)

                raw_pages = source.get("source_pages") or []
                page_numbers = []

                if isinstance(raw_pages, (list, tuple)):
                    for page in raw_pages:
                        if (
                            isinstance(page, int)
                            and not isinstance(page, bool)
                            and page >= 0
                            and page not in page_numbers
                        ):
                            page_numbers.append(page)

                citations.append({
                    "document_id": str(document_id) if document_id else "",
                    "page_numbers": page_numbers,
                    "chunk_id": str(chunk_id) if chunk_id else "",
                })

        # 6. Persist the exchange when a conversation was supplied.
        self._store_conversation_messages(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=tenant_id,
            user_question=question,
            assistant_answer=answer,
        )

        # 7. Return the API result.
        return {
            "answer": answer,
            "citations": citations,
            "status": "completed",
            "context": context,
        }
