
"""
Unit tests for the questions API endpoint using TestClient with unittest.

Tests the questions endpoint without calling Gemini API, MongoDB, or Qdrant.
"""

import unittest
from unittest.mock import MagicMock, patch

from fastapi import Depends, HTTPException
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.api.dependencies import (
    get_current_user,
    get_current_tenant_membership,
)


class TestQuestionsAPI(unittest.TestCase):
    """API tests for /tenants/{tenant_id}/questions endpoint."""

    def setUp(self):
        self.test_user = MagicMock(spec=["id"])
        self.test_user.id = "user_123"

        app.dependency_overrides.clear()

        def mock_get_current_user():
            return self.test_user

        def mock_get_current_tenant_membership(
            tenant_id: str,
            current_user=Depends(get_current_user),
        ):
            return {
                "user_id": current_user.id,
                "tenant_id": tenant_id,
            }

        app.dependency_overrides[get_current_user] = mock_get_current_user
        app.dependency_overrides[
            get_current_tenant_membership
        ] = mock_get_current_tenant_membership

        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()

    def _post_with_mocks(
        self,
        payload,
        generation_result=None,
        generation_side_effect=None,
        conversation=None,
        profile=None,
    ):
        """Send a request while mocking all external services."""

        with (
            patch(
                "backend.app.api.questions.build_retrieval_pipeline"
            ) as mock_pipeline,
            patch(
                "backend.app.api.questions.GenerationService"
            ) as mock_generation_class,
            patch(
                "backend.app.api.questions.GeminiService"
            ),
            patch(
                "backend.app.api.questions.PromptTemplates"
            ),
            patch(
                "backend.app.api.questions.ConversationService"
            ) as mock_conversation_class,
            patch(
                "backend.app.api.questions.ProfessionalProfileService"
            ) as mock_profile_class,
        ):
            mock_pipeline.return_value = MagicMock()

            mock_generation_service = MagicMock()

            if generation_side_effect is not None:
                mock_generation_service.generate_answer.side_effect = (
                    generation_side_effect
                )
            else:
                mock_generation_service.generate_answer.return_value = (
                    generation_result or {
                        "answer": "Test answer.",
                        "citations": [],
                        "status": "completed",
                        "context": "Test context.",
                    }
                )

            mock_generation_class.return_value = mock_generation_service

            mock_conversation_service = MagicMock()
            mock_conversation_service.get_conversation.return_value = (
                conversation
            )
            mock_conversation_class.return_value = (
                mock_conversation_service
            )

            mock_profile_service = MagicMock()
            mock_profile_service.get_profile.return_value = profile
            mock_profile_class.return_value = mock_profile_service

            response = self.client.post(
                "/tenants/t_1/questions",
                json=payload,
            )

            return response, mock_generation_service

    # --------------------------------------------------
    # Test 1: Valid request
    # --------------------------------------------------

    def test_ask_question_valid_request(self):
        expected_answer = (
            "Selon la politique de l'entreprise, "
            "les employés ont droit à 30 jours de congés par an."
        )

        result = {
            "answer": expected_answer,
            "citations": [
                {
                    "document_id": "doc_1",
                    "page_numbers": [1, 2],
                    "chunk_id": "chunk_1",
                }
            ],
            "status": "completed",
            "context": "Contexte documentaire.",
        }

        response, mock_service = self._post_with_mocks(
            {
                "question": "Quelle est la politique de congés ?",
                "conversation_id": None,
                "professional_profile_id": None,
                "include_citations": True,
            },
            generation_result=result,
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(data["status"], "completed")
        self.assertEqual(data["answer"], expected_answer)
        self.assertEqual(len(data["citations"]), 1)
        self.assertEqual(
            data["citations"][0]["document_id"],
            "doc_1",
        )

        mock_service.generate_answer.assert_called_once()

        kwargs = mock_service.generate_answer.call_args.kwargs

        self.assertEqual(
            kwargs["question"],
            "Quelle est la politique de congés ?",
        )
        self.assertEqual(kwargs["tenant_id"], "t_1")
        self.assertEqual(kwargs["user_id"], "user_123")
        self.assertIsNone(kwargs["conversation_id"])
        self.assertTrue(kwargs["include_citations"])

    # --------------------------------------------------
    # Test 2: Missing question
    # --------------------------------------------------

    def test_ask_question_missing_question(self):
        response = self.client.post(
            "/tenants/t_1/questions",
            json={
                "conversation_id": None,
                "professional_profile_id": None,
                "include_citations": True,
            },
        )

        self.assertEqual(response.status_code, 422)

    # --------------------------------------------------
    # Test 3: Empty question
    # --------------------------------------------------

    def test_ask_question_empty_question(self):
        response = self.client.post(
            "/tenants/t_1/questions",
            json={
                "question": "",
                "conversation_id": None,
                "professional_profile_id": None,
                "include_citations": True,
            },
        )

        self.assertEqual(response.status_code, 422)

    # --------------------------------------------------
    # Test 4: Unauthenticated user
    # --------------------------------------------------

    def test_ask_question_unauthenticated(self):

        def deny_authentication():
            raise HTTPException(
                status_code=401,
                detail="Not authenticated",
            )

        app.dependency_overrides[get_current_user] = (
            deny_authentication
        )

        response = self.client.post(
            "/tenants/t_1/questions",
            json={
                "question": "Test",
                "conversation_id": None,
                "professional_profile_id": None,
                "include_citations": True,
            },
        )

        self.assertEqual(response.status_code, 401)

    # --------------------------------------------------
    # Test 5: User without tenant access
    # --------------------------------------------------

    def test_ask_question_without_tenant_access(self):

        def deny_tenant_access(
            tenant_id: str,
            current_user=Depends(get_current_user),
        ):
            raise HTTPException(
                status_code=403,
                detail="Access denied",
            )

        app.dependency_overrides[
            get_current_tenant_membership
        ] = deny_tenant_access

        response = self.client.post(
            "/tenants/t_1/questions",
            json={
                "question": "Test",
                "conversation_id": None,
                "professional_profile_id": None,
                "include_citations": True,
            },
        )

        self.assertEqual(response.status_code, 403)

    # --------------------------------------------------
    # Test 6: Nonexistent conversation
    # --------------------------------------------------

    def test_ask_question_nonexistent_conversation(self):
        response, _ = self._post_with_mocks(
            {
                "question": "Test",
                "conversation_id": "nonexistent_conv",
                "professional_profile_id": None,
                "include_citations": True,
            },
            conversation=None,
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.json()["detail"],
            "Conversation not found.",
        )

    # --------------------------------------------------
    # Test 7: Nonexistent professional profile
    # --------------------------------------------------

    def test_ask_question_nonexistent_profile(self):
        response, _ = self._post_with_mocks(
            {
                "question": "Test",
                "conversation_id": None,
                "professional_profile_id": "nonexistent_profile",
                "include_citations": True,
            },
            profile=None,
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.json()["detail"],
            "Professional profile not found.",
        )

    # --------------------------------------------------
    # Test 8: Response with citations
    # --------------------------------------------------

    def test_ask_question_returns_completed_with_citations(self):
        result = {
            "answer": "Réponse documentée avec citations.",
            "citations": [
                {
                    "document_id": "doc_1",
                    "page_numbers": [5],
                    "chunk_id": "chunk_1",
                }
            ],
            "status": "completed",
            "context": "Contexte de test.",
        }

        response, _ = self._post_with_mocks(
            {
                "question": "Test citations",
                "conversation_id": None,
                "professional_profile_id": None,
                "include_citations": True,
            },
            generation_result=result,
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(data["status"], "completed")
        self.assertEqual(
            data["answer"],
            "Réponse documentée avec citations.",
        )
        self.assertEqual(len(data["citations"]), 1)

        citation = data["citations"][0]

        self.assertEqual(citation["document_id"], "doc_1")
        self.assertEqual(citation["page_numbers"], [5])
        self.assertEqual(citation["chunk_id"], "chunk_1")

    # --------------------------------------------------
    # Test 9: Insufficient information
    # --------------------------------------------------

    def test_ask_question_insufficient_information(self):
        result = {
            "answer": (
                "Les sources disponibles ne contiennent pas "
                "assez d'informations pour répondre."
            ),
            "citations": [],
            "status": "insufficient_information",
            "context": "",
        }

        response, _ = self._post_with_mocks(
            {
                "question": "Question sans réponse possible",
                "conversation_id": None,
                "professional_profile_id": None,
                "include_citations": True,
            },
            generation_result=result,
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(
            data["status"],
            "insufficient_information",
        )
        self.assertEqual(data["citations"], [])
        self.assertEqual(
            data["answer"],
            result["answer"],
        )

    # --------------------------------------------------
    # Test 10: ValueError
    # --------------------------------------------------

    def test_ask_question_value_error(self):
        response, _ = self._post_with_mocks(
            {
                "question": "Test",
                "conversation_id": None,
                "professional_profile_id": None,
                "include_citations": True,
            },
            generation_side_effect=ValueError(
                "Invalid question format"
            ),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.json())

    # --------------------------------------------------
    # Test 11: Internal error
    # --------------------------------------------------

    def test_ask_question_internal_error(self):
        response, _ = self._post_with_mocks(
            {
                "question": "Test",
                "conversation_id": None,
                "professional_profile_id": None,
                "include_citations": True,
            },
            generation_side_effect=RuntimeError(
                "Unexpected error"
            ),
        )

        self.assertEqual(response.status_code, 500)

        detail = response.json()["detail"]

        self.assertNotIn("Unexpected error", detail)
        self.assertEqual(
            detail,
            "An error occurred while generating the answer.",
        )

    # --------------------------------------------------
    # Test 12: OpenAPI schema
    # --------------------------------------------------

    
    def test_ask_question_openapi_schema(self):
        """Verify the questions endpoint is correctly exposed in OpenAPI."""

        openapi_schema = app.openapi()

        # Verify the endpoint exists.
        self.assertIn(
            "/tenants/{tenant_id}/questions",
            openapi_schema["paths"],
        )

        # Access POST directly instead of using chained get().
        endpoint = openapi_schema["paths"][
            "/tenants/{tenant_id}/questions"
        ]

        self.assertIn("post", endpoint)

        post_operation = endpoint["post"]

        # Verify the request body.
        request_body = post_operation["requestBody"]

        question_schema_ref = (
            request_body["content"]["application/json"]["schema"]["$ref"]
        )

        schema_name = question_schema_ref.split("/")[-1]

        question_schema = openapi_schema["components"]["schemas"][
            schema_name
        ]

        properties = question_schema["properties"]
        required_fields = question_schema.get("required", [])

        # Verify question field.
        self.assertIn("question", properties)
        self.assertIn("question", required_fields)
        self.assertEqual(properties["question"]["type"], "string")

        # Verify optional fields.
        self.assertIn("conversation_id", properties)
        self.assertIn("professional_profile_id", properties)
        self.assertIn("include_citations", properties)

        self.assertEqual(
            properties["include_citations"]["type"],
            "boolean",
        )




if __name__ == "__main__":
    unittest.main(verbosity=2)
