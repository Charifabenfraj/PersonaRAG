
from datetime import datetime, timezone

from pydantic import ValidationError

from backend.app.models.document import (
    DocumentCreate,
    DocumentPublic,
    DocumentStatusUpdate
)


def test_document_model():

    print("=" * 60)
    print("   PERSONARAG - DOCUMENT MODEL TEST")
    print("=" * 60)

    # ==========================================
    # 1. VALID DOCUMENT CREATION
    # ==========================================

    print("\n[1/4] Testing valid document data...")

    document = DocumentCreate(
        filename="rapport.pdf",
        original_filename="rapport_financier.pdf",
        file_type="pdf",
        content_type="application/pdf",
        file_size=2048000,
        tenant_id="507f1f77bcf86cd799439011",
        uploaded_by="507f191e810c19729de860ea",
        storage_path="storage/test/rapport.pdf"
    )

    assert document.file_type == "pdf"
    assert document.file_size == 2048000

    print("SUCCESS: Valid document accepted!")

    # ==========================================
    # 2. INVALID FILE TYPE
    # ==========================================

    print("\n[2/4] Testing invalid file type...")

    try:
        DocumentCreate(
            filename="virus.exe",
            original_filename="virus.exe",
            file_type="exe",
            content_type="application/octet-stream",
            file_size=1000,
            tenant_id="tenant123",
            uploaded_by="user123",
            storage_path="storage/virus.exe"
        )

        raise AssertionError("Invalid file type was accepted!")

    except ValidationError:
        print("SUCCESS: Invalid file type rejected!")

    # ==========================================
    # 3. INVALID FILE SIZE
    # ==========================================

    print("\n[3/4] Testing invalid file size...")

    try:
        DocumentCreate(
            filename="empty.pdf",
            original_filename="empty.pdf",
            file_type="pdf",
            content_type="application/pdf",
            file_size=0,
            tenant_id="tenant123",
            uploaded_by="user123",
            storage_path="storage/empty.pdf"
        )

        raise AssertionError("Invalid file size was accepted!")

    except ValidationError:
        print("SUCCESS: Invalid file size rejected!")

    # ==========================================
    # 4. PUBLIC DOCUMENT MODEL
    # ==========================================

    print("\n[4/4] Testing public document model...")

    public_document = DocumentPublic(
        _id="507f1f77bcf86cd799439011",
        filename="rapport.pdf",
        original_filename="rapport_financier.pdf",
        file_type="pdf",
        content_type="application/pdf",
        file_size=2048000,
        tenant_id="507f1f77bcf86cd799439011",
        uploaded_by="507f191e810c19729de860ea",
        storage_path="storage/test/rapport.pdf",
        status="uploaded",
        version=1,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )

    assert public_document.id == "507f1f77bcf86cd799439011"
    assert public_document.status == "uploaded"

    print("SUCCESS: Public document model validated!")

    print("\n" + "=" * 60)
    print("ALL DOCUMENT MODEL TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    test_document_model()
