
import shutil
import uuid
from pathlib import Path
from unittest.mock import patch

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


def test_document_versioning_api():

    print("=" * 65)
    print("       PERSONARAG - DOCUMENT VERSIONING API TEST")
    print("=" * 65)

    unique_id = uuid.uuid4().hex[:12]
    password = "PersonaRAG-Test-2026"

    emails = {
        "alice": f"version_alice_{unique_id}@example.com",
        "bob": f"version_bob_{unique_id}@example.com",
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

            print("\n[1/7] Registering test users...")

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

            print("\n[2/7] Authenticating test users...")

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

                headers[name] = {
                    "Authorization": (
                        f"Bearer {response.json()['access_token']}"
                    )
                }

            print("SUCCESS: Test users authenticated!")

            # ==========================================
            # 3. CREATE WORKSPACE
            # ==========================================

            print("\n[3/7] Creating Alice's workspace...")

            workspace_response = client.post(
                "/tenants",
                headers=headers["alice"],
                json={
                    "name": f"Versioning Workspace {unique_id}",
                    "description": "Document versioning API test",
                },
            )

            assert workspace_response.status_code == 201, (
                workspace_response.text
            )

            tenant_id = workspace_response.json()["id"]

            endpoint = f"/tenants/{tenant_id}/documents"

            print("SUCCESS: Workspace created!")

            # ==========================================
            # 4. UPLOAD VERSION 1
            # ==========================================

            print("\n[4/7] Uploading document version 1...")

            v1_content = (
                b"PersonaRAG document version 1. "
                b"This is the original content."
            )

            with patch(
                "backend.app.api.documents.process_document.delay"
            ) as mock_task:

                v1_response = client.post(
                    endpoint,
                    headers=headers["alice"],
                    files={
                        "file": (
                            "project_report.txt",
                            v1_content,
                            "text/plain",
                        )
                    },
                )

                assert v1_response.status_code == 201, (
                    v1_response.text
                )

                v1 = v1_response.json()
                v1_id = v1["id"]

                mock_task.assert_called_once_with(
                    v1_id,
                    tenant_id,
                )

            assert v1["tenant_id"] == tenant_id
            assert v1["uploaded_by"] == users["alice"]["id"]
            assert v1["version"] == 1
            assert v1["is_current"] is True
            assert v1["document_group_id"]
            assert v1["previous_version_id"] is None

            v1_path = Path(v1["storage_path"])

            assert v1_path.exists()
            assert v1_path.read_bytes() == v1_content

            print("SUCCESS: Version 1 uploaded!")
            print("SUCCESS: Version 1 metadata verified!")
            print("SUCCESS: Version 1 physical file verified!")

            # ==========================================
            # 5. UPLOAD VERSION 2
            # ==========================================

            print("\n[5/7] Uploading document version 2...")

            v2_content = (
                b"PersonaRAG document version 2. "
                b"This is the updated content."
            )

            with patch(
                "backend.app.api.documents.process_document.delay"
            ) as mock_task:

                v2_response = client.post(
                    f"{endpoint}/{v1_id}/versions",
                    headers=headers["alice"],
                    files={
                        "file": (
                            "project_report_v2.txt",
                            v2_content,
                            "text/plain",
                        )
                    },
                )

                assert v2_response.status_code == 201, (
                    v2_response.text
                )

                v2 = v2_response.json()
                v2_id = v2["id"]

                mock_task.assert_called_once_with(
                    v2_id,
                    tenant_id,
                )

            assert v2["tenant_id"] == tenant_id
            assert v2["version"] == 2
            assert v2["document_group_id"] == v1["document_group_id"]
            assert v2["previous_version_id"] == v1_id
            assert v2["is_current"] is True

            v2_path = Path(v2["storage_path"])

            assert v2_path.exists()
            assert v2_path.read_bytes() == v2_content

            print("SUCCESS: Version 2 uploaded!")
            print("SUCCESS: Version 2 metadata verified!")
            print("SUCCESS: Version 2 physical file verified!")

            # ==========================================
            # 6. VERIFY HISTORY AND CURRENT VERSION
            # ==========================================

            print("\n[6/7] Verifying version history and current version...")

            # Retrieve version 1 again.
            v1_get_response = client.get(
                f"{endpoint}/{v1_id}",
                headers=headers["alice"],
            )

            assert v1_get_response.status_code == 200, (
                v1_get_response.text
            )

            v1_after_update = v1_get_response.json()

            assert v1_after_update["version"] == 1
            assert v1_after_update["is_current"] is False

            print("SUCCESS: Version 1 preserved as historical version!")

            # Retrieve all versions.
            history_response = client.get(
                f"{endpoint}/{v1_id}/versions",
                headers=headers["alice"],
            )

            assert history_response.status_code == 200, (
                history_response.text
            )

            history = history_response.json()

            assert len(history) == 2, history

            history_by_version = {
                item["version"]: item
                for item in history
            }

            assert 1 in history_by_version
            assert 2 in history_by_version

            assert history_by_version[1]["id"] == v1_id
            assert history_by_version[2]["id"] == v2_id

            assert history_by_version[1]["is_current"] is False
            assert history_by_version[2]["is_current"] is True

            print("SUCCESS: Complete version history retrieved!")

            # Retrieve current version.
            current_response = client.get(
                f"{endpoint}/{v1_id}/current",
                headers=headers["alice"],
            )

            assert current_response.status_code == 200, (
                current_response.text
            )

            current_document = current_response.json()

            assert current_document["id"] == v2_id
            assert current_document["version"] == 2
            assert current_document["is_current"] is True

            print("SUCCESS: Current version correctly identified!")

            # A historical version cannot be used as the parent.
            historical_upload = client.post(
                f"{endpoint}/{v1_id}/versions",
                headers=headers["alice"],
                files={
                    "file": (
                        "project_report_v3.txt",
                        b"Invalid version creation from historical version",
                        "text/plain",
                    )
                },
            )

            assert historical_upload.status_code == 409, (
                historical_upload.text
            )

            print("SUCCESS: Historical version cannot create a new version!")

            # ==========================================
            # 7. VERIFY TENANT ISOLATION AND FINAL STATE
            # ==========================================

            print("\n[7/7] Verifying tenant isolation and final state...")

            # Bob is not a member of Alice's workspace.
            unauthorized_history = client.get(
                f"{endpoint}/{v1_id}/versions",
                headers=headers["bob"],
            )

            assert unauthorized_history.status_code == 403

            unauthorized_version = client.post(
                f"{endpoint}/{v1_id}/versions",
                headers=headers["bob"],
                files={
                    "file": (
                        "unauthorized.txt",
                        b"Unauthorized version",
                        "text/plain",
                    )
                },
            )

            assert unauthorized_version.status_code == 403

            print("SUCCESS: Cross-tenant history access rejected!")
            print("SUCCESS: Cross-tenant version upload rejected!")

            # Verify database records.
            stored_versions = document_repository.collection.find({
                "tenant_id": tenant_id,
                "document_group_id": v1["document_group_id"],
            })

            stored_versions = list(stored_versions)

            assert len(stored_versions) == 2

            current_count = sum(
                1 for item in stored_versions
                if item.get("is_current") is True
            )

            assert current_count == 1

            print("SUCCESS: Exactly two versions stored in MongoDB!")
            print("SUCCESS: Exactly one current version exists!")

            # Verify both original files still exist.
            assert v1_path.exists()
            assert v2_path.exists()

            assert v1_path.read_bytes() == v1_content
            assert v2_path.read_bytes() == v2_content

            print("SUCCESS: Both physical versions remain accessible!")

        print("\n" + "=" * 65)
        print("ALL DOCUMENT VERSIONING API TESTS PASSED!")
        print("=" * 65)

    finally:

        print("\nCleaning temporary versioning test data...")

        if tenant_id is not None:

            stored_documents = list(
                document_repository.collection.find({
                    "tenant_id": tenant_id
                })
            )

            for stored_document in stored_documents:

                storage_path = stored_document.get("storage_path")

                if storage_path:
                    document_storage.delete_file(storage_path)

            content_repository.collection.delete_many({
                "tenant_id": tenant_id
            })

            document_repository.collection.delete_many({
                "tenant_id": tenant_id
            })

            tenant_directory = (
                document_storage.root / tenant_id
            ).resolve()

            if tenant_directory.is_relative_to(document_storage.root):

                if tenant_directory.exists():
                    shutil.rmtree(tenant_directory)

        # Find temporary users.
        test_users = list(
            user_repository.collection.find({
                "email": {"$in": list(emails.values())}
            })
        )

        user_ids = [
            user["_id"] for user in test_users
        ]

        # Find workspaces created by these users.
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
        print("SUCCESS: Temporary memberships cleaned up!")
        print("SUCCESS: Temporary users and workspaces cleaned up!")


if __name__ == "__main__":
    test_document_versioning_api()
