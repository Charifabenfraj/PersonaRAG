# PersonaRAG

**Your Personalized RAG Assistant**

PersonaRAG is an AI-powered, multi-tenant platform that provides personalized answers based on users' uploaded documents and professional profiles.

## Features

- Secure authentication and multi-tenant access.
- Document upload, processing and indexing.
- OCR for scanned documents.
- Hybrid search (Dense + Sparse Retrieval).
- Reranking and context-aware generation.
- Personalized AI responses using Gemini.
- Conversation history and memory.
- LLM-as-a-Judge for answer evaluation.
- Retrieval and generation performance evaluation.

## Tech Stack

- **Backend:** FastAPI, Python
- **Frontend:** Next.js, TypeScript
- **Database:** MongoDB
- **Vector Database:** Qdrant
- **Cache & Tasks:** Redis, Celery
- **Storage:** MinIO
- **AI:** Gemini, Sentence Transformers

## Architecture

PersonaRAG combines document processing, hybrid retrieval, reranking and LLM-based generation to deliver relevant and personalized responses while maintaining tenant isolation.

## Project Status

Core backend features and evaluation experiments have been implemented. Frontend development is in progress.

---

*PersonaRAG — Intelligent retrieval. Personalized answers.*
