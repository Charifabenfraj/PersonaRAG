"""
MongoDB repository for storing Judge evaluation results.

Provides tenant-isolated persistence for LLM-as-a-Judge evaluations,
following the existing repository patterns in the codebase.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId

from backend.app.core.database import get_database


class JudgeRepository:
    """MongoDB repository for Judge evaluation results."""

    def __init__(self):
        self.collection = get_database()["judge_evaluations"]
        self.ensure_indexes()

    def ensure_indexes(self):
        """Create indexes for efficient querying."""
        self.collection.create_index(
            [
                ("tenant_id", 1),
                ("created_at", -1),
            ],
            name="tenant_evaluation_timestamp",
        )

        self.collection.create_index(
            [
                ("conversation_id", 1),
                ("tenant_id", 1),
            ],
            name="conversation_evaluation",
        )

        self.collection.create_index(
            [
                ("user_id", 1),
                ("tenant_id", 1),
            ],
            name="user_evaluations",
        )

    def _to_object_id(self, id_str: str) -> Optional[ObjectId]:
        """Convert a string to MongoDB ObjectId."""
        if not isinstance(id_str, str) or not ObjectId.is_valid(id_str):
            return None
        return ObjectId(id_str)

    def _serialize_result(self, result: dict) -> dict:
        """Convert MongoDB ObjectId to string for public API."""
        if result is None:
            return None

        result = result.copy()
        result["id"] = str(result.pop("_id", None))
        return result

    def save_evaluation(
        self,
        tenant_id: str,
        user_id: str,
        conversation_id: Optional[str],
        question: str,
        answer: str,
        context: str,
        citations: Optional[List[Dict[str, Any]]],
        judge_result: "JudgeResult",
        retrieved_context_refs: Optional[List[Dict[str, Any]]] = None,
    ) -> dict:
        """
        Store a Judge evaluation result.

        Args:
            tenant_id: Tenant identifier for isolation.
            user_id: User identifier.
            conversation_id: Conversation ID when available.
            question: Original user question.
            answer: Generated answer.
            context: Retrieved document context.
            citations: Page-level citations.
            judge_result: Validated JudgeResult model instance.
            retrieved_context_refs: References to retrieved context chunks.

        Returns:
            The created evaluation document with id field.
        """
        now = datetime.now(timezone.utc)

        document = {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "question": question,
            "answer": answer,
            "context": context,
            "citations": citations or [],
            "judge_model": judge_result.judge_model,
            "judge_provider": judge_result.judge_provider,
            "overall_score": judge_result.overall_score,
            "faithfulness_score": judge_result.faithfulness_score.score,
            "relevance_score": judge_result.relevance_score.score,
            "completeness_score": judge_result.completeness_score.score,
            "citation_support_score": judge_result.citation_support_score.score,
            "pass_decision": judge_result.pass_decision,
            "unsupported_claims": judge_result.unsupported_claims,
            "missing_information": judge_result.missing_information,
            "citation_verification": judge_result.citation_verification,
            "recommendations": judge_result.recommendations,
            "prompt_version": judge_result.prompt_version,
            "evaluation_version": judge_result.evaluation_version,
            "retry_attempt": judge_result.retry_attempt,
            "total_attempts": judge_result.total_attempts,
            "status": "completed" if judge_result.pass_decision else "failed",
            "created_at": now,
        }

        if retrieved_context_refs is not None:
            document["retrieved_context_refs"] = retrieved_context_refs

        result = self.collection.insert_one(document)
        return self._serialize_result(
            self.collection.find_one({"_id": result.inserted_id})
        )

    def get_evaluation(
        self,
        evaluation_id: str,
        tenant_id: str,
    ) -> Optional[dict]:
        """
        Retrieve a single evaluation by ID and tenant.

        Enforces tenant isolation by filtering on tenant_id.
        """
        object_id = self._to_object_id(evaluation_id)
        if object_id is None:
            return None

        document = self.collection.find_one({
            "_id": object_id,
            "tenant_id": tenant_id,
        })

        return self._serialize_result(document)

    def list_evaluations_by_tenant(
        self,
        tenant_id: str,
        user_id: Optional[str] = None,
        limit: int = 50,
        skip: int = 0,
    ) -> List[dict]:
        """
        List evaluations for a tenant, with optional user filtering.

        Returns most recent evaluations first.
        """
        filter_dict = {"tenant_id": tenant_id}

        if user_id:
            filter_dict["user_id"] = user_id

        cursor = self.collection.find(filter_dict).sort(
            "created_at", -1
        ).skip(skip).limit(limit)

        return [
            self._serialize_result(document)
            for document in cursor
        ]

    def list_evaluations_by_conversation(
        self,
        conversation_id: str,
        tenant_id: str,
        limit: int = 50,
    ) -> List[dict]:
        """
        List evaluations for a specific conversation.

        Enforces tenant isolation.
        """
        from bson import ObjectId

        if not ObjectId.is_valid(conversation_id):
            return []

        cursor = self.collection.find({
            "conversation_id": conversation_id,
            "tenant_id": tenant_id,
        }).sort("created_at", -1).limit(limit)

        return [
            self._serialize_result(document)
            for document in cursor
        ]

    def get_evaluations_by_threshold(
        self,
        tenant_id: str,
        minimum_score: float,
    ) -> List[dict]:
        """
        Get evaluations for a tenant that scored below a threshold
        (e.g., for quality review or retry triggering).
        """
        filter_dict = {
            "tenant_id": tenant_id,
            "overall_score": {"$lt": minimum_score},
        }

        cursor = self.collection.find(filter_dict).sort(
            "created_at", -1
        )

        return [
            self._serialize_result(document)
            for cursor in [cursor]
            for document in cursor
        ]

    def get_failed_evaluations(
        self,
        tenant_id: str,
    ) -> List[dict]:
        """
        Get all failed evaluations for a tenant.

        Useful for identifying answers that need correction or review.
        """
        filter_dict = {"tenant_id": tenant_id, "pass_decision": False}

        cursor = self.collection.find(filter_dict).sort(
            "created_at", -1
        )

        return [
            self._serialize_result(document)
            for cursor in [cursor]
            for document in cursor
        ]