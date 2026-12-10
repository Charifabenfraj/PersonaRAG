
import shutil
import tempfile
import time
import uuid
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.storage import document_storage
from backend.app.repositories.user_repository import UserRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.membership_repository import MembershipRepository
from backend.app.repositories.document_repository import DocumentRepository
from backend.app.repositories.document_content_repository import (
    DocumentContentRepository,
)


def create_scanned_pdf(path: Path):
    """Create a real scanned PDF containing text as an image."""

    image_path = path.with_name("ocr_test.png")

    source = pymupdf.open()
    page = source.new_page(width=595, height=842)

    page.insert_text(
        (60, 150),
        "PersonaRAG OCR Integration Test",
        fontsize=24,
        fontname="helv",
    )
    page.insert_text(
        (60, 210),
        "Celery must extract this scanned document.",
        fontsize=18,
        fontname="helv",
    )

    pixmap = page.get_pixmap(
        dpi=250,
        colorspace=pymupdf.csRGB,
        alpha=False,
    )
    pixmap.save(str(image_path))
    source.close()

    output = pymupdf.open()
    scanned_page = output.new_page(width=595, height=842)
    scanned_page.insert_image(
        scanned_page.rect,
        filename=str(image_path),
    )
    output.save(str(path))
    output.close()

    image_path.unlink(missing_ok=True)


def test_document_ocr_e2e():

    print("=" * 65)
    print("PERSONARAG - OCR DOCUMENT PROCESSING E2E TEST")
    print("=" * 65)

    unique_id = uuid.uuid4().hex[:12]
    password = "PersonaRAG-Test-2026"
    email = f"ocr_{unique_id}@example.com"

    user_repository = UserRepository()
    tenant_repository = TenantRepository()
    membership_repository = MembershipRepository()
    document_repository = DocumentRepository()
    content_repository = DocumentContentRepository()

    tenant_id = None
    document_id = None
    stored_file_path = None

    try:
        # Generate a real scanned PDF.
        with tempfile.TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "scanned_test.pdf"
            create_scanned_pdf(pdf_path)
            pdf_bytes = pdf_path.read_bytes()

        with TestClient(app) as client:

            # 1. Register user.
            print("\n[1/7] Registering test user...")

            register_response = client.post(
                "/auth/register",
                json={
                    "email": email,
                    "password": password,
                    "full_name": "OCR Integration Test",
                },
            )
            assert register_response.status_code == 201, (
                register_response.text
            )

            # 2. Login.
            print("[2/7] Authenticating test user...")

            login_response = client.post(
                "/auth/login",
                json={
                    "email": email,
                    "password": password,
                },
            )
            assert login_response.status_code == 200, (
                login_response.text
            )

            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # 3. Create tenant.
            print("[3/7] Creating test workspace...")

            workspace_response = client.post(
                "/tenants",
                headers=headers,
                json={
                    "name": f"OCR Test {unique_id}",
                    "slug": f"ocr-test-{unique_id}",
                },
            )
            assert workspace_response.status_code == 201, (
                workspace_response.text
            )

            tenant_id = workspace_response.json()["id"]
            endpoint = f"/tenants/{tenant_id}/documents"

            # 4. Upload scanned PDF.
            print("[4/7] Uploading scanned PDF...")

            upload_response = client.post(
                endpoint,
                headers=headers,
                files={
                    "file": (
                        "scanned_test.pdf",
                        pdf_bytes,
                        "application/pdf",
                    )
                },
            )
            assert upload_response.status_code == 201, (
                upload_response.text
            )

            uploaded_document = upload_response.json()
            document_id = uploaded_document["id"]

            # 5. Wait for Celery processing.
            print("[5/7] Waiting for OCR processing...")

            deadline = time.time() + 90
            final_document = None

            while time.time() < deadline:
                response = client.get(
                    f"{endpoint}/{document_id}",
                    headers=headers,
                )
                assert response.status_code == 200, response.text

                final_document = response.json()
                current_status = final_document["status"]

                print(f"    Current status: {current_status}")

                if current_status == "processed":
                    break

                if current_status == "failed":
                    raise AssertionError(
                        "Celery document processing failed."
                    )

                time.sleep(1)

            else:
                raise TimeoutError(
                    "OCR processing did not finish within 90 seconds."
                )

            # 6. Verify OCR content in MongoDB.
            print("[6/7] Verifying extracted OCR content...")

            content = content_repository.get_content(
                document_id,
                tenant_id,
            )

            assert content is not None, (
                "Extracted content was not saved."
            )

            extracted_text = content["text"]

            assert "PersonaRAG OCR Integration Test" in extracted_text
            assert "Celery must extract this scanned document" in extracted_text

            metadata = content["metadata"]

            assert metadata["ocr_used"] is True
            assert metadata["ocr_pages"] == [1]

            assert final_document["page_count"] == 1

            # Verify tenant isolation.
            assert content_repository.get_content(
                document_id,
                str(uuid.uuid4()),
            ) is None

            print("SUCCESS: OCR text stored in MongoDB!")
            print("SUCCESS: OCR metadata verified!")
            print("SUCCESS: Tenant isolation verified!")

            # 7. Final result.
            print("[7/7] OCR E2E verification completed!")

            print("\nExtracted text:")
            print(extracted_text)

            print("\nOCR metadata:")
            print(metadata)

            print("\nSUCCESS: Real OCR pipeline works!")

    finally:
        print("\nCleaning temporary test data...")

        # Retrieve the stored file path before deleting the document.
        if document_id and tenant_id:
            try:
                document_record = document_repository.get_document_by_id(
                    document_id,
                    tenant_id,
                )

                if document_record:
                    stored_file_path = (
                        document_record.get("storage_path")
                        or stored_file_path
                    )

            except Exception as exc:
                print(f"Document lookup cleanup warning: {exc}")

        # Delete extracted OCR content.
        if document_id and tenant_id:
            try:
                content_repository.delete_content(
                    document_id,
                    tenant_id,
                )
                print("SUCCESS: Extracted content cleaned up!")

            except Exception as exc:
                print(f"Content cleanup warning: {exc}")

        # Delete the original document record.
        if document_id and tenant_id:
            try:
                document_repository.delete_document(
                    document_id,
                    tenant_id,
                )
                print("SUCCESS: Document record cleaned up!")

            except Exception as exc:
                print(f"Document cleanup warning: {exc}")

        # Delete the original PDF file.
        if stored_file_path:
            try:
                document_storage.delete_file(stored_file_path)
                print("SUCCESS: PDF file cleaned up!")

            except Exception as exc:
                print(f"File cleanup warning: {exc}")

        # Delete the tenant membership.
        if tenant_id:
            try:
                test_user = user_repository.get_by_email(email)

                if test_user:
                    membership = (
                        membership_repository.get_by_user_and_tenant(
                            str(test_user["_id"]),
                            tenant_id,
                        )
                    )

                    if membership:
                        membership_repository.delete_membership(
                            str(membership["_id"])
                        )
                        print("SUCCESS: Membership cleaned up!")

            except Exception as exc:
                print(f"Membership cleanup warning: {exc}")

        # Delete the test workspace.
        if tenant_id:
            try:
                tenant_repository.delete_tenant(tenant_id)
                print("SUCCESS: Workspace cleaned up!")

            except Exception as exc:
                print(f"Tenant cleanup warning: {exc}")

            # Remove only this test tenant's storage directory.
            try:
                storage_root = document_storage.root.resolve()
                tenant_directory = (
                    storage_root / tenant_id
                ).resolve()

                if tenant_directory.is_relative_to(storage_root):
                    if tenant_directory.exists():
                        shutil.rmtree(tenant_directory)

                print("SUCCESS: Tenant storage cleaned up!")

            except Exception as exc:
                print(f"Storage cleanup warning: {exc}")

        # Delete only the uniquely generated test user.
        try:
            result = user_repository.collection.delete_one({
                "email": email.lower()
            })

            if result.deleted_count:
                print("SUCCESS: Test user cleaned up!")

        except Exception as exc:
            print(f"User cleanup warning: {exc}")


if __name__ == "__main__":
    test_document_ocr_e2e()
