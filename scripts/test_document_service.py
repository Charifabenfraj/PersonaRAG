
from uuid import uuid4

from backend.app.services.document_service import DocumentService


def test_document_service():

    print("=" * 60)
    print("   PERSONARAG - DOCUMENT SERVICE TEST")
    print("=" * 60)

    service = DocumentService()

    tenant_id = f"service_test_{uuid4().hex}"
    document_id = None

    try:
        # ==========================================
        # 1. CREATE DOCUMENT
        # ==========================================

        print("\n[1/6] Testing document creation...")

        document_data = {
            "filename": "service_report.pdf",
            "original_filename": "original_report.pdf",
            "file_type": "pdf",
            "content_type": "application/pdf",
            "file_size": 1500000,
            "tenant_id": tenant_id,
            "uploaded_by": "test_user",
            "storage_path": "storage/test/service_report.pdf"
        }

        document = service.create_document(document_data)

        assert document is not None
        assert document["status"] == "uploaded"

        document_id = document["id"]

        print("SUCCESS: Document created through service!")

        # ==========================================
        # 2. GET DOCUMENT
        # ==========================================

        print("\n[2/6] Testing document retrieval...")

        retrieved = service.get_document(
            document_id,
            tenant_id
        )

        assert retrieved is not None
        assert retrieved["id"] == document_id

        print("SUCCESS: Document retrieved!")

        # ==========================================
        # 3. PAGINATION
        # ==========================================

        print("\n[3/6] Testing tenant document listing...")

        documents = service.get_tenant_documents(
            tenant_id,
            skip=0,
            limit=10
        )

        assert len(documents) == 1
        assert documents[0]["id"] == document_id

        print("SUCCESS: Tenant document listing works!")

        # ==========================================
        # 4. STATUS UPDATE
        # ==========================================

        print("\n[4/6] Testing document status update...")

        updated = service.update_document_status(
            document_id,
            tenant_id,
            "processed"
        )

        assert updated is not None
        assert updated["status"] == "processed"

        print("SUCCESS: Document status updated!")

        # ==========================================
        # 5. METADATA UPDATE
        # ==========================================

        print("\n[5/6] Testing metadata update and validation...")

        updated = service.update_document_metadata(
            document_id,
            tenant_id,
            {
                "language": "fr",
                "page_count": 15,
                "tenant_id": "unauthorized_tenant",
                "storage_path": "unauthorized/path"
            }
        )

        assert updated["language"] == "fr"
        assert updated["page_count"] == 15
        assert updated["tenant_id"] == tenant_id
        assert updated["storage_path"] == document_data["storage_path"]

        print("SUCCESS: Safe metadata update verified!")

        # ==========================================
        # 6. INVALID INPUTS AND DELETION
        # ==========================================

        print("\n[6/6] Testing invalid inputs and deletion...")

        try:
            service.update_document_status(
                document_id,
                tenant_id,
                "unknown_status"
            )
            raise AssertionError("Invalid status was accepted!")

        except ValueError:
            print("SUCCESS: Invalid status rejected!")

        try:
            service.get_tenant_documents(
                tenant_id,
                skip=0,
                limit=500
            )
            raise AssertionError("Invalid pagination was accepted!")

        except ValueError:
            print("SUCCESS: Invalid pagination rejected!")

        try:
            service.update_document_metadata(
                document_id,
                tenant_id,
                {"tenant_id": "another_tenant"}
            )
            raise AssertionError("Protected metadata was accepted!")

        except ValueError:
            print("SUCCESS: Protected metadata rejected!")

        deleted = service.delete_document(
            document_id,
            tenant_id
        )

        assert deleted is True

        document_id = None

        print("SUCCESS: Document deleted!")

        print("\n" + "=" * 60)
        print("ALL DOCUMENT SERVICE TESTS PASSED!")
        print("=" * 60)

    finally:
        if document_id is not None:
            service.delete_document(
                document_id,
                tenant_id
            )


if __name__ == "__main__":
    test_document_service()
