
from uuid import uuid4

from bson import ObjectId

from backend.app.core.database import get_database
from backend.app.repositories.document_content_repository import (
    DocumentContentRepository,
)


def main():
    print("=" * 60)
    print("PERSONARAG - DOCUMENT CONTENT REPOSITORY TEST")
    print("=" * 60)

    repository = DocumentContentRepository()
    collection = get_database()["document_contents"]

    tenant_a = f"test_tenant_{uuid4().hex}"
    tenant_b = f"test_tenant_{uuid4().hex}"
    document_id = str(ObjectId())

    try:
        print("\n[1/5] Testing content creation...")

        content = repository.save_content(
            document_id=document_id,
            tenant_id=tenant_a,
            content_data={
                "text": "PersonaRAG is a personalized RAG platform.",
                "pages": [
                    {
                        "number": 1,
                        "text": "PersonaRAG is a personalized RAG platform."
                    }
                ],
                "metadata": {
                    "title": "PersonaRAG Introduction",
                    "author": "Test User"
                },
                "page_count": 1,
            },
        )

        assert content is not None
        assert content["document_id"] == document_id
        assert content["tenant_id"] == tenant_a
        assert content["text"] == (
            "PersonaRAG is a personalized RAG platform."
        )

        print("SUCCESS: Content created!")

        print("\n[2/5] Testing content retrieval...")

        retrieved = repository.get_content(
            document_id=document_id,
            tenant_id=tenant_a,
        )

        assert retrieved is not None
        assert retrieved["pages"][0]["number"] == 1
        assert retrieved["metadata"]["title"] == (
            "PersonaRAG Introduction"
        )

        print("SUCCESS: Content retrieved!")

        print("\n[3/5] Testing content replacement...")

        updated = repository.save_content(
            document_id=document_id,
            tenant_id=tenant_a,
            content_data={
                "text": "Updated extracted text.",
                "pages": [
                    {
                        "number": 1,
                        "text": "Updated extracted text."
                    },
                    {
                        "number": 2,
                        "text": "Second page."
                    },
                ],
                "metadata": {
                    "title": "Updated document"
                },
                "page_count": 2,
            },
        )

        assert updated["text"] == "Updated extracted text."
        assert updated["page_count"] == 2

        count = collection.count_documents({
            "document_id": ObjectId(document_id),
            "tenant_id": tenant_a,
        })

        assert count == 1

        print("SUCCESS: Content replaced without duplicates!")

        print("\n[4/5] Testing tenant isolation...")

        other_tenant_content = repository.get_content(
            document_id=document_id,
            tenant_id=tenant_b,
        )

        assert other_tenant_content is None

        print("SUCCESS: Other tenant cannot access this content!")

        print("\n[5/5] Testing safe deletion...")

        deleted = repository.delete_content(
            document_id=document_id,
            tenant_id=tenant_b,
        )

        assert deleted is False

        still_exists = repository.get_content(
            document_id=document_id,
            tenant_id=tenant_a,
        )

        assert still_exists is not None

        deleted = repository.delete_content(
            document_id=document_id,
            tenant_id=tenant_a,
        )

        assert deleted is True

        assert repository.get_content(
            document_id=document_id,
            tenant_id=tenant_a,
        ) is None

        print("SUCCESS: Tenant-safe deletion!")

        print("\n" + "=" * 60)
        print("ALL DOCUMENT CONTENT REPOSITORY TESTS PASSED!")
        print("=" * 60)

    finally:
        collection.delete_many({
            "document_id": ObjectId(document_id),
            "tenant_id": tenant_a,
        })


if __name__ == "__main__":
    main()
