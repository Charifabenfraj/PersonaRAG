
from datetime import datetime, timezone
from uuid import uuid4

from backend.app.repositories.document_repository import DocumentRepository


def test_document_repository():

    print("=" * 60)
    print("   PERSONARAG - DOCUMENT REPOSITORY TEST")
    print("=" * 60)

    repository = DocumentRepository()

    tenant_a = f"tenant_a_{uuid4().hex}"
    tenant_b = f"tenant_b_{uuid4().hex}"

    document_id = None

    try:
        # ==========================================
        # 1. CREATE DOCUMENT
        # ==========================================

        print("\n[1/5] Testing document creation...")

        document_data = {
            "filename": "rapport.pdf",
            "original_filename": "rapport_original.pdf",
            "file_type": "pdf",
            "content_type": "application/pdf",
            "file_size": 2048000,
            "tenant_id": tenant_a,
            "uploaded_by": "test_user",
            "storage_path": "storage/test/rapport.pdf"
        }

        document = repository.create_document(document_data)

        assert document is not None
        assert document["tenant_id"] == tenant_a
        assert document["status"] == "uploaded"
        assert document["version"] == 1

        document_id = document["id"]

        print("SUCCESS: Document created!")

        # ==========================================
        # 2. GET DOCUMENT
        # ==========================================

        print("\n[2/5] Testing document retrieval...")

        retrieved = repository.get_document_by_id(
            document_id,
            tenant_a
        )

        assert retrieved is not None
        assert retrieved["id"] == document_id

        print("SUCCESS: Document retrieved!")

        # ==========================================
        # 3. TENANT ISOLATION
        # ==========================================

        print("\n[3/5] Testing tenant isolation...")

        unauthorized = repository.get_document_by_id(
            document_id,
            tenant_b
        )

        assert unauthorized is None

        print("SUCCESS: Cross-tenant access rejected!")

        # ==========================================
        # 4. UPDATE DOCUMENT
        # ==========================================

        print("\n[4/5] Testing document update...")

        updated = repository.update_document(
            document_id,
            tenant_a,
            {
                "status": "processed",
                "page_count": 12,
                "tenant_id": tenant_b
            }
        )

        assert updated is not None
        assert updated["status"] == "processed"
        assert updated["page_count"] == 12

        # The tenant_id must remain unchanged.
        assert updated["tenant_id"] == tenant_a

        print("SUCCESS: Document updated safely!")

        # ==========================================
        # 5. DELETE DOCUMENT
        # ==========================================

        print("\n[5/5] Testing tenant-safe deletion...")

        unauthorized_delete = repository.delete_document(
            document_id,
            tenant_b
        )

        assert unauthorized_delete is False

        still_exists = repository.get_document_by_id(
            document_id,
            tenant_a
        )

        assert still_exists is not None

        deleted = repository.delete_document(
            document_id,
            tenant_a
        )

        assert deleted is True

        print("SUCCESS: Tenant-safe deletion verified!")

        print("\n" + "=" * 60)
        print("ALL DOCUMENT REPOSITORY TESTS PASSED!")
        print("=" * 60)

    finally:
        # Cleanup in case a test fails before deletion.
        if document_id is not None:
            repository.delete_document(
                document_id,
                tenant_a
            )


if __name__ == "__main__":
    test_document_repository()
