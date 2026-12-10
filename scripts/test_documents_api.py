
import shutil
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.config import settings
from backend.app.core.storage import document_storage

from backend.app.repositories.user_repository import UserRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.membership_repository import MembershipRepository
from backend.app.repositories.document_repository import DocumentRepository
from backend.app.repositories.document_content_repository import (
    DocumentContentRepository,
)


def test_documents_api():

    print("=" * 60)
    print("       PERSONARAG - DOCUMENT UPLOAD API TEST")
    print("=" * 60)

    unique_id = uuid.uuid4().hex[:12]
    password = "PersonaRAG-Test-2026"

    emails = {
        "alice": f"alice_{unique_id}@example.com",
        "bob": f"bob_{unique_id}@example.com",
    }

    user_repository = UserRepository()
    tenant_repository = TenantRepository()
    membership_repository = MembershipRepository()
    document_repository = DocumentRepository()
    content_repository = DocumentContentRepository()

    tenant_id = None

    try:

        with TestClient(app) as client:

            # ==========================================
            # 1. REGISTER USERS
            # ==========================================

            print("\n[1/8] Registering test users...")

            users = {}

            for name, email in emails.items():

                response = client.post(
                    "/auth/register",
                    json={
                        "email": email,
                        "password": password,
                        "full_name": name.capitalize(),
                    },
                )

                assert response.status_code == 201, response.text

                users[name] = response.json()

            print("SUCCESS: Test users registered!")

            # ==========================================
            # 2. AUTHENTICATE USERS
            # ==========================================

            print("\n[2/8] Authenticating users...")

            headers = {}

            for name, email in emails.items():

                response = client.post(
                    "/auth/login",
                    json={
                        "email": email,
                        "password": password,
                    },
                )

                assert response.status_code == 200, response.text

                token = response.json()["access_token"]

                headers[name] = {
                    "Authorization": f"Bearer {token}"
                }

            print("SUCCESS: Users authenticated!")

            # ==========================================
            # 3. CREATE WORKSPACE
            # ==========================================

            print("\n[3/8] Creating Alice's workspace...")

            workspace_response = client.post(
                "/tenants",
                headers=headers["alice"],
                json={
                    "name": f"Documents Workspace {unique_id}",
                    "description": "Documents upload API test",
                },
            )

            assert workspace_response.status_code == 201, (
                workspace_response.text
            )

            tenant_id = workspace_response.json()["id"]

            endpoint = f"/tenants/{tenant_id}/documents"

            print("SUCCESS: Workspace created!")

            # ==========================================
            # 4. TEST AUTHENTICATION AND MEMBERSHIP
            # ==========================================

            print("\n[4/8] Testing authentication and access control...")

            # Unauthenticated access
            unauthenticated = client.get(endpoint)

            assert unauthenticated.status_code == 401

            print("SUCCESS: Unauthenticated access rejected!")

            # Non-member access
            outsider_response = client.get(
                endpoint,
                headers=headers["bob"],
            )

            assert outsider_response.status_code == 403

            print("SUCCESS: Non-member access rejected!")

            # Non-member upload
            outsider_upload = client.post(
                endpoint,
                headers=headers["bob"],
                files={
                    "file": (
                        "unauthorized.txt",
                        b"Unauthorized upload",
                        "text/plain",
                    )
                },
            )

            assert outsider_upload.status_code == 403

            print("SUCCESS: Unauthorized upload rejected!")

            # ==========================================
            # 5. TEST REAL FILE UPLOAD AND CELERY
            # ==========================================

            print("\n[5/8] Testing real TXT file upload...")

            content = b"PersonaRAG real document upload test."

            # Mock Celery delay to avoid requiring Redis.
            with patch(
                "backend.app.api.documents.process_document.delay"
            ) as mock_task:

                upload_response = client.post(
                    endpoint,
                    headers=headers["alice"],
                    files={
                        "file": (
                            "persona_report.txt",
                            content,
                            "text/plain",
                        )
                    },
                )

                assert upload_response.status_code == 201, (
                    upload_response.text
                )

                document = upload_response.json()

                document_id = document["id"]

                # Verify that the asynchronous task was dispatched.
                mock_task.assert_called_once_with(
                    document_id,
                    tenant_id,
                )

            print("SUCCESS: Celery processing task dispatched!")

            # Verify document metadata.
            assert document["tenant_id"] == tenant_id

            assert document["uploaded_by"] == users["alice"]["id"]

            assert document["original_filename"] == "persona_report.txt"

            assert document["file_type"] == "txt"

            assert document["file_size"] == len(content)

            assert document["status"] == "uploaded"

            assert document["filename"] != "persona_report.txt"

            print("SUCCESS: MongoDB metadata registered!")

            # Verify original physical file.
            stored_path = Path(document["storage_path"])

            assert stored_path.exists()

            assert stored_path.read_bytes() == content

            assert stored_path.parent.name == tenant_id

            print("SUCCESS: Original file stored correctly!")

            print("SUCCESS: Tenant-specific storage verified!")

            # ==========================================
            # 6. TEST FILE VALIDATION
            # ==========================================

            print("\n[6/8] Testing file security validation...")

            # Unsupported extension.
            invalid_extension = client.post(
                endpoint,
                headers=headers["alice"],
                files={
                    "file": (
                        "malware.exe",
                        b"Not an allowed document",
                        "application/octet-stream",
                    )
                },
            )

            assert invalid_extension.status_code == 400

            print("SUCCESS: Unsupported extension rejected!")

            # Incorrect content for PDF extension.
            invalid_content = client.post(
                endpoint,
                headers=headers["alice"],
                files={
                    "file": (
                        "fake_report.pdf",
                        b"This is not a PDF file",
                        "application/pdf",
                    )
                },
            )

            assert invalid_content.status_code == 400

            print("SUCCESS: Incorrect file content rejected!")

            # File larger than configured limit.
            max_size = settings.MAX_DOCUMENT_SIZE_MB * 1024 * 1024

            oversized_content = b"A" * (max_size + 1)

            oversized_response = client.post(
                endpoint,
                headers=headers["alice"],
                files={
                    "file": (
                        "oversized.txt",
                        oversized_content,
                        "text/plain",
                    )
                },
            )

            assert oversized_response.status_code == 413

            print("SUCCESS: Oversized document rejected!")

            # ==========================================
            # 7. TEST LISTING AND TENANT ISOLATION
            # ==========================================

            print("\n[7/8] Testing listing and tenant isolation...")

            list_response = client.get(
                endpoint,
                headers=headers["alice"],
            )

            assert list_response.status_code == 200, list_response.text

            documents = list_response.json()

            assert len(documents) == 1

            assert documents[0]["id"] == document_id

            print("SUCCESS: Document listing works!")

            # Retrieve document.
            get_response = client.get(
                f"{endpoint}/{document_id}",
                headers=headers["alice"],
            )

            assert get_response.status_code == 200

            assert get_response.json()["id"] == document_id

            print("SUCCESS: Document retrieval works!")

            # Cross-tenant access.
            unauthorized_get = client.get(
                f"{endpoint}/{document_id}",
                headers=headers["bob"],
            )

            assert unauthorized_get.status_code == 403

            print("SUCCESS: Cross-tenant access rejected!")

            # ==========================================
            # 8. VERIFY FINAL DOCUMENT STATE
            # ==========================================

            print("\n[8/8] Verifying final document state...")

            final_documents = document_repository.get_documents_by_tenant(
                tenant_id,
                0,
                100,
            )

            assert len(final_documents) == 1

            assert str(
                final_documents[0].get(
                    "_id",
                    final_documents[0].get("id"),
                )
            ) == document_id

            print("SUCCESS: Only the valid document was registered!")

        print("\n" + "=" * 60)
        print("ALL DOCUMENT UPLOAD API TESTS PASSED!")
        print("=" * 60)

    finally:

        print("\nCleaning temporary test data...")

        if tenant_id is not None:

            # Delete physical files.
            stored_documents = document_repository.collection.find({
                "tenant_id": tenant_id
            })

            for stored_document in stored_documents:

                storage_path = stored_document.get("storage_path")

                if storage_path:
                    document_storage.delete_file(storage_path)

            # Delete extracted document contents.
            content_repository.collection.delete_many({
                "tenant_id": tenant_id
            })

            # Delete document metadata.
            document_repository.collection.delete_many({
                "tenant_id": tenant_id
            })

            # Remove tenant storage directory.
            tenant_directory = (
                document_storage.root / tenant_id
            ).resolve()

            if tenant_directory.is_relative_to(document_storage.root):

                if tenant_directory.exists():
                    shutil.rmtree(tenant_directory)

        # Find test users.
        test_users = list(
            user_repository.collection.find({
                "email": {"$in": list(emails.values())}
            })
        )

        user_ids = [
            user["_id"] for user in test_users
        ]

        # Find test workspaces.
        test_tenants = list(
            tenant_repository.collection.find({
                "created_by": {
                    "$in": [str(user_id) for user_id in user_ids]
                }
            })
        )

        tenant_ids = [
            tenant["_id"] for tenant in test_tenants
        ]

        # Delete memberships.
        if user_ids or tenant_ids:

            membership_repository.collection.delete_many({
                "$or": [
                    {"user_id": {"$in": user_ids}},
                    {"tenant_id": {"$in": tenant_ids}},
                ]
            })

        # Delete workspaces.
        if tenant_ids:

            tenant_repository.collection.delete_many({
                "_id": {"$in": tenant_ids}
            })

        # Delete users.
        if user_ids:

            user_repository.collection.delete_many({
                "_id": {"$in": user_ids}
            })

        print("SUCCESS: Temporary files cleaned up!")
        print("SUCCESS: Temporary document contents cleaned up!")
        print("SUCCESS: Temporary documents cleaned up!")
        print("SUCCESS: Temporary users cleaned up!")
        print("SUCCESS: Temporary workspaces cleaned up!")


if __name__ == "__main__":
    test_documents_api()
