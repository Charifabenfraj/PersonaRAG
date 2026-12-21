
"""
Unit tests for GenerationService with mocks.

Tests the full RAG pipeline without calling Gemini API or modifying databases.
Uses unittest.mock to patch external dependencies.
"""

import unittest
from unittest.mock import MagicMock, patch, PropertyMock

from ai_engine.generation.generation_service import GenerationService
from ai_engine.generation.prompt_templates import PromptTemplates
from ai_engine.retrieval.retrieval_pipeline import RetrievalPipeline


class TestGenerationServiceWithMocks(unittest.TestCase):
    """GenerationService unit tests using mocks."""

    def setUp(self):
        """Set up test fixtures before each test method."""
        self.mock_gemini = MagicMock()
        self.mock_prompt_templates = MagicMock(spec=PromptTemplates)
        self.mock_retrieval_pipeline = MagicMock(spec=RetrievalPipeline)
        self.mock_conversation_service = MagicMock()

        self.service = GenerationService(
            retrieval_pipeline=self.mock_retrieval_pipeline,
            gemini_service=self.mock_gemini,
            prompt_templates=self.mock_prompt_templates,
            conversation_service=self.mock_conversation_service,
        )

    # ---- Test 1: Document-based response with valid context ----

    def test_generate_answer_with_valid_context(self):
        """Test document-grounded answer generation with valid context."""
        # Arrange: Mock pipeline result with valid context and chunks
        mock_context_dict = {
            "context": "Ceci est le contexte documentaire pertinent.",
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du document 1 sur la politique de congés.",
                    "source_pages": [1, 2],
                }
            ],
            "sources": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "source_pages": [1, 2],
                    "source": "Document: doc_1 | Pages: 1, 2 | Chunk: chunk_1",
                }
            ],
            "total_tokens": 50,
            "max_tokens": 3000,
        }

        mock_pipeline_result = {
            "status": "completed",
            "context": mock_context_dict,
            "reranked_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du document 1 sur la politique de congés.",
                    "source_pages": [1, 2],
                    "rerank_score": 0.95,
                }
            ],
            "filtered_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du document 1 sur la politique de congés.",
                    "source_pages": [1, 2],
                }
            ],
        }

        # Mock Gemini response
        self.mock_gemini.generate.return_value = "Selon la politique de l'entreprise..."

        # Mock retrieval pipeline run
        self.mock_retrieval_pipeline.run.return_value = mock_pipeline_result

        # Act
        result = self.service.generate_answer(
            question="Quelle est la politique de congés ?",
            tenant_id="tenant_1",
            user_id="user_1",
        )

        # Assert
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["answer"], "Selon la politique de l'entreprise...")
        self.assertTrue(len(result["citations"]) > 0)
        # Check citation has document_id and page_numbers
        citation = result["citations"][0]
        self.assertEqual(citation["document_id"], "doc_1")
        self.assertIn(1, citation["page_numbers"])
        self.assertIn(2, citation["page_numbers"])
        # Verify Gemini was called
        self.mock_gemini.generate.assert_called_once()

    # ---- Test 2: Empty context ----

    def test_generate_answer_with_empty_context(self):
        """Test insufficient information when context is empty."""
        # Arrange: Mock pipeline result with empty context
        mock_pipeline_result = {
            "status": "completed",
            "context": {},  # Empty dict - context_dict.get("context", "") returns ""
            "reranked_chunks": [],
            "filtered_chunks": [],
            "sources": [],
        }

        # Mock Gemini response for insufficient info
        self.mock_gemini.generate.return_value = "Les sources disponibles ne contiennent pas assez d'informations..."

        self.mock_retrieval_pipeline.run.return_value = mock_pipeline_result

        # Act
        result = self.service.generate_answer(
            question="Quelle est la politique de congés ?",
            tenant_id="tenant_1",
            user_id="user_1",
        )

        # Assert
        self.assertEqual(result["status"], "insufficient_information")
        self.assertEqual(result["answer"], "Les sources disponibles ne contiennent pas assez d'informations...")
        self.assertEqual(result["citations"], [])
        # Verify insufficient info prompt was built
        self.mock_prompt_templates.build_insufficient_information_prompt.assert_called_once()

    # ---- Test 3: Retrieval skipped (greeting) ----

    def test_generate_answer_with_skipped_retrieval(self):
        """Test handling of status='skipped' from retrieval pipeline (greetings)."""
        # Arrange: Mock pipeline result with status="skipped"
        # The pipeline returns context dict with "context": "" when skipped
        mock_context_dict = {
            "context": "",
            "chunks": [],
            "sources": [],
            "total_tokens": 0,
            "max_tokens": 3000,
        }
        mock_pipeline_result = {
            "status": "skipped",
            "context": mock_context_dict,
            "reranked_chunks": [],
            "filtered_chunks": [],
            "sources": [],
        }

        self.mock_gemini.generate.return_value = "Bonjour ! Comment puis-je vous aider ?"

        self.mock_retrieval_pipeline.run.return_value = mock_pipeline_result

        # Act
        result = self.service.generate_answer(
            question="Bonjour",
            tenant_id="tenant_1",
            user_id="user_1",
        )

        # Assert
        self.assertEqual(result["status"], "insufficient_information")
        # The sufficient context check fails because context is empty
        self.mock_gemini.generate.assert_called_once()

    # ---- Test 4: Sources without page numbers ----

    def test_generate_answer_sources_without_pages(self):
        """Test citation building when source_pages is empty/missing."""
        # Arrange: Mock pipeline result with chunks that have no source_pages
        mock_context_dict = {
            "context": "Contexte sans informations de page.",
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte sans numéros de page.",
                    # No source_pages field
                }
            ],
            "sources": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "source_pages": [],  # Empty source_pages
                    "source": "Document: doc_1 | Chunk: chunk_1",  # No Pages: in source string
                }
            ],
            "total_tokens": 50,
            "max_tokens": 3000,
        }

        mock_pipeline_result = {
            "status": "completed",
            "context": mock_context_dict,
            "reranked_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte sans numéros de page.",
                    "source_pages": [],
                    "rerank_score": 0.9,
                }
            ],
            "filtered_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte sans numéros de page.",
                }
            ],
        }

        self.mock_gemini.generate.return_value = "Voici la réponse sans référence de page."

        self.mock_retrieval_pipeline.run.return_value = mock_pipeline_result

        # Act
        result = self.service.generate_answer(
            question="Sans page",
            tenant_id="tenant_1",
            user_id="user_1",
        )

        # Assert
        self.assertEqual(result["status"], "completed")
        # Should have citation but with empty page_numbers (no pages available)
        self.assertTrue(len(result["citations"]) > 0)
        citation = result["citations"][0]
        self.assertEqual(citation["document_id"], "doc_1")
        self.assertEqual(citation["page_numbers"], [])  # No pages
        self.assertEqual(citation["chunk_id"], "chunk_1")

    # ---- Test 5: Multiple documents and chunks ----

    def test_generate_answer_multiple_documents_chunks(self):
        """Test with multiple documents and multiple chunks."""
        # Arrange: Mock pipeline result with 2 documents, 2 chunks each
        mock_context_dict = {
            "context": "Contexte avec plusieurs documents.",
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Document 1, chunk 1.",
                    "source_pages": [1],
                },
                {
                    "chunk_id": "chunk_2",
                    "document_id": "doc_1",
                    "text": "Document 1, chunk 2.",
                    "source_pages": [2],
                },
                {
                    "chunk_id": "chunk_3",
                    "document_id": "doc_2",
                    "text": "Document 2, chunk 1.",
                    "source_pages": [1],
                },
            ],
            "sources": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "source_pages": [1],
                    "source": "Document: doc_1 | Pages: 1 | Chunk: chunk_1",
                },
                {
                    "chunk_id": "chunk_2",
                    "document_id": "doc_1",
                    "source_pages": [2],
                    "source": "Document: doc_1 | Pages: 2 | Chunk: chunk_2",
                },
                {
                    "chunk_id": "chunk_3",
                    "document_id": "doc_2",
                    "source_pages": [1],
                    "source": "Document: doc_2 | Pages: 1 | Chunk: chunk_3",
                },
            ],
            "total_tokens": 100,
            "max_tokens": 3000,
        }

        mock_pipeline_result = {
            "status": "completed",
            "context": mock_context_dict,
            "reranked_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Document 1, chunk 1.",
                    "source_pages": [1],
                    "rerank_score": 0.98,
                },
                {
                    "chunk_id": "chunk_3",
                    "document_id": "doc_2",
                    "text": "Document 2, chunk 1.",
                    "source_pages": [1],
                    "rerank_score": 0.92,
                },
                {
                    "chunk_id": "chunk_2",
                    "document_id": "doc_1",
                    "text": "Document 1, chunk 2.",
                    "source_pages": [2],
                    "rerank_score": 0.88,
                },
            ],
            "filtered_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Document 1, chunk 1.",
                    "source_pages": [1],
                },
                {
                    "chunk_id": "chunk_3",
                    "document_id": "doc_2",
                    "text": "Document 2, chunk 1.",
                    "source_pages": [1],
                },
                {
                    "chunk_id": "chunk_2",
                    "document_id": "doc_1",
                    "text": "Document 1, chunk 2.",
                    "source_pages": [2],
                },
            ],
        }

        self.mock_gemini.generate.return_value = "Réponse multi-documents."

        self.mock_retrieval_pipeline.run.return_value = mock_pipeline_result

        # Act
        result = self.service.generate_answer(
            question="Question multi-documents",
            tenant_id="tenant_1",
            user_id="user_1",
        )

        # Assert
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result["citations"]), 3)  # 3 citations, one per chunk
        citation_ids = [c["chunk_id"] for c in result["citations"]]
        self.assertIn("chunk_1", citation_ids)
        self.assertIn("chunk_2", citation_ids)
        self.assertIn("chunk_3", citation_ids)
        # Check document IDs are correct
        citation_docs = [c["document_id"] for c in result["citations"]]
        self.assertIn("doc_1", citation_docs)
        self.assertIn("doc_2", citation_docs)
        # Check page numbers are correct
        for citation in result["citations"]:
            self.assertIn(citation["page_numbers"], [[1], [2], [1]])

    # ---- Test 6: No incorrect or duplicate citations ----

    def test_generate_answer_no_incorrect_duplicate_citations(self):
        """Test that citations are correct with no duplicates or incorrect pages."""
        # Arrange: Mock with source_entries that could cause duplicates if not handled
        mock_context_dict = {
            "context": "Contexte de test.",
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1, 2],
                },
                {
                    "chunk_id": "chunk_2",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 2.",
                    "source_pages": [1, 2],  # Same pages as chunk_1, different chunk
                },
            ],
            "sources": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "source_pages": [1, 2],
                    "source": "Document: doc_1 | Pages: 1, 2 | Chunk: chunk_1",
                },
                {
                    "chunk_id": "chunk_2",
                    "document_id": "doc_1",
                    "source_pages": [1, 2],
                    "source": "Document: doc_1 | Pages: 1, 2 | Chunk: chunk_2",
                },
            ],
            "total_tokens": 50,
            "max_tokens": 3000,
        }

        mock_pipeline_result = {
            "status": "completed",
            "context": mock_context_dict,
            "reranked_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1, 2],
                    "rerank_score": 0.95,
                },
                {
                    "chunk_id": "chunk_2",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 2.",
                    "source_pages": [1, 2],
                    "rerank_score": 0.90,
                },
            ],
            "filtered_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1, 2],
                },
                {
                    "chunk_id": "chunk_2",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 2.",
                    "source_pages": [1, 2],
                },
            ],
        }

        self.mock_gemini.generate.return_value = "Réponse de test."

        self.mock_retrieval_pipeline.run.return_value = mock_pipeline_result

        # Act
        result = self.service.generate_answer(
            question="Test citations",
            tenant_id="tenant_1",
            user_id="user_1",
        )

        # Assert
        self.assertEqual(result["status"], "completed")
        # Should have exactly 2 citations (no deduplication issue since different chunk_ids)
        self.assertEqual(len(result["citations"]), 2)
        citation_ids = [c["chunk_id"] for c in result["citations"]]
        self.assertEqual(len(set(citation_ids)), 2)  # No duplicate chunk_ids
        self.assertEqual(citation_ids, ["chunk_1", "chunk_2"])
        # Each citation should have document_id "doc_1" and page_numbers [1, 2]
        for citation in result["citations"]:
            self.assertEqual(citation["document_id"], "doc_1")
            self.assertEqual(sorted(citation["page_numbers"]), [1, 2])

    # ---- Test 7: Professional profile retrieval ----

    def test_generate_answer_with_professional_profile(self):
        """Test professional profile integration."""
        # Arrange
        mock_context_dict = {
            "context": "Contexte de test.",
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                }
            ],
            "sources": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "source_pages": [1],
                    "source": "Document: doc_1 | Pages: 1 | Chunk: chunk_1",
                }
            ],
            "total_tokens": 50,
            "max_tokens": 3000,
        }

        # Mock professional profile service
        mock_profile = MagicMock()
        mock_profile.profile_text = "Profil professionnel de test - Expert en développement logiciel."
        mock_profile_service = MagicMock()
        mock_profile_service.get_profile.return_value = mock_profile

        self.mock_gemini.generate.return_value = "Réponse avec profil professionnel."

        self.mock_retrieval_pipeline.run.return_value = {
            "status": "completed",
            "context": mock_context_dict,
            "reranked_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                    "rerank_score": 0.95,
                }
            ],
            "filtered_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                }
            ],
        }

        # Act with professional_profile="provided" (not None, so service profile not used)
        result = self.service.generate_answer(
            question="Question avec profil",
            tenant_id="tenant_1",
            user_id="user_1",
            professional_profile="Profil fourni directement",  # Not None, so service not called
        )

        # Assert
        self.assertEqual(result["status"], "completed")
        # When professional_profile is provided (not None), the service.get_profile should NOT be called
        # Because the condition is: if self.professional_profile_service is not None and professional_profile is None
        # Since professional_profile is "Profil fourni directement" (not None), service is skipped
        self.mock_gemini.generate.assert_called_once()

    # ---- Test 8: Conversation history retrieval ----

    def test_generate_answer_with_conversation_history(self):
        """Test conversation history integration."""
        # Arrange
        mock_context_dict = {
            "context": "Contexte de test.",
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                }
            ],
            "sources": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "source_pages": [1],
                    "source": "Document: doc_1 | Pages: 1 | Chunk: chunk_1",
                }
            ],
            "total_tokens": 50,
            "max_tokens": 3000,
        }

        # Mock conversation service using the shared mock
        mock_conv = MagicMock()
        mock_conv.messages = [
            {"role": "user", "content": "Question précédente sur la politique"},
            {"role": "assistant", "content": "La politique de congés est..."},
        ]
        self.mock_conversation_service.get_conversation.return_value = mock_conv

        self.mock_gemini.generate.return_value = "Réponse en tenant compte de l'historique."

        self.mock_retrieval_pipeline.run.return_value = {
            "status": "completed",
            "context": mock_context_dict,
            "reranked_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                    "rerank_score": 0.95,
                }
            ],
            "filtered_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                }
            ],
        }

        # Act with conversation_id provided
        result = self.service.generate_answer(
            question="Nouvelle question",
            tenant_id="tenant_1",
            user_id="user_1",
            conversation_id="conv_123",
        )

        # Assert
        self.assertEqual(result["status"], "completed")
        # Verify conversation service was called with correct parameters
        self.mock_conversation_service.get_conversation.assert_called_once_with(
            conversation_id="conv_123",
            user_id="user_1",
            tenant_id="tenant_1",
        )
        # Verify that conversation history was built from the retrieved messages
        # The history should contain the user and assistant messages
        # Check that generate was called (prompt was built with history)
        self.mock_gemini.generate.assert_called_once()

    # ---- Test 9: Conversation message storage ----

    def test_generate_answer_stores_conversation_messages(self):
        """Test that user and assistant messages are stored in conversation."""
        # Arrange
        mock_context_dict = {
            "context": "Contexte de test.",
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                }
            ],
            "sources": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "source_pages": [1],
                    "source": "Document: doc_1 | Pages: 1 | Chunk: chunk_1",
                }
            ],
            "total_tokens": 50,
            "max_tokens": 3000,
        }

        self.mock_gemini.generate.return_value = "Réponse à stocker."

        self.mock_retrieval_pipeline.run.return_value = {
            "status": "completed",
            "context": mock_context_dict,
            "reranked_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                    "rerank_score": 0.95,
                }
            ],
            "filtered_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                }
            ],
        }

        # Act with conversation_id provided
        result = self.service.generate_answer(
            question="Question à stocker",
            tenant_id="tenant_1",
            user_id="user_1",
            conversation_id="conv_456",
        )

        # Assert
        self.assertEqual(result["status"], "completed")
        # Verify add_message was called exactly twice: once for user, once for assistant
        self.assertEqual(
            self.mock_conversation_service.add_message.call_count,
            2,
        )
        # Récupérer les deux appels avec .kwargs (arguments nommés)
        calls = self.mock_conversation_service.add_message.call_args_list
        user_call = calls[0].kwargs
        assistant_call = calls[1].kwargs
        # Le dictionnaire message_data est transmis en paramètre nommé
        user_message = user_call["message_data"]
        assistant_message = assistant_call["message_data"]
        self.assertEqual(user_message["role"], "user")
        self.assertEqual(user_message["content"], "Question à stocker")
        self.assertEqual(assistant_message["role"], "assistant")
        self.assertEqual(assistant_message["content"], "Réponse à stocker.")

    # ---- Test 10: Generation errors ----

    def test_generate_answer_gemini_error(self):
        """Test error handling when Gemini generation fails."""
        # Arrange
        mock_context_dict = {
            "context": "Contexte de test.",
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                }
            ],
            "sources": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "source_pages": [1],
                    "source": "Document: doc_1 | Pages: 1 | Chunk: chunk_1",
                }
            ],
            "total_tokens": 50,
            "max_tokens": 3000,
        }

        # Make Gemini generate raise an exception
        self.mock_gemini.generate.side_effect = Exception("Gemini API error")

        self.mock_retrieval_pipeline.run.return_value = {
            "status": "completed",
            "context": mock_context_dict,
            "reranked_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                    "rerank_score": 0.95,
                }
            ],
            "filtered_chunks": [
                {
                    "chunk_id": "chunk_1",
                    "document_id": "doc_1",
                    "text": "Texte du chunk 1.",
                    "source_pages": [1],
                }
            ],
        }

        # Act & Assert
        with self.assertRaises(Exception) as context:
            self.service.generate_answer(
                question="Question qui fait échouer Gemini",
                tenant_id="tenant_1",
                user_id="user_1",
            )
        # The exception should propagate (not be masked)
        self.assertIn("Gemini API error", str(context.exception))


# ---- Test 11: Insufficient info with context from skipped retrieval ----

    def test_insufficient_info_with_skipped_context(self):
        """Test that status='skipped' from pipeline results in insufficient_information."""
        # Arrange: Pipeline returns the empty_context dict from the greeting skip
        empty_context_dict = {
            "context": "",
            "chunks": [],
            "sources": [],
            "total_tokens": 0,
            "max_tokens": 3000,
        }
        # The pipeline result has "context" key containing this dict
        mock_pipeline_result = {
            "status": "skipped",
            "context": empty_context_dict,
            "reranked_chunks": [],
            "filtered_chunks": [],
            "sources": [],
        }

        self.mock_gemini.generate.return_value = "Je n'ai pas compris votre question."

        self.mock_retrieval_pipeline.run.return_value = mock_pipeline_result

        # Act
        result = self.service.generate_answer(
            question="Bonjour comment ça va",
            tenant_id="tenant_1",
            user_id="user_1",
        )

        # Assert
        self.assertEqual(result["status"], "insufficient_information")
        self.assertEqual(result["answer"], "Je n'ai pas compris votre question.")
        self.assertEqual(result["citations"], [])


if __name__ == "__main__":
    unittest.main()