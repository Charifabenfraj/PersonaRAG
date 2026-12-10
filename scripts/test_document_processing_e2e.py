
import os
import shutil
import time
import uuid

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


def _read_polling_timeout() -> int:
    """Read the polling timeout from the environment.

    Defaults to 300 seconds, which is long enough to cover the
    Celery retry policy (max_retries=3, default_retry_delay=60).
    """

    raw_value = os.environ.get("PERSONARAG_E2E_TIMEOUT", "300")

    try:
        timeout_seconds = int(raw_value)
    except ValueError:
        return 300

    if timeout_seconds <= 0:
        return 300

    return timeout_seconds


def _await_terminal_status(
    document_repository: DocumentRepository,
    tenant_id: str,
    grace_seconds: int = 120,
    poll_interval: int = 2,
) -> bool:
    """Wait for the document to reach a terminal status.

    Returns True when cleanup is safe: every document of this
    tenant is processed, failed, or no longer exists.

    Returns False when a document is still uploaded or processing,
    meaning the Celery task may still be running or scheduled for
    a retry. Temporary test data must NOT be deleted then.
    """

    terminal_statuses = {"processed", "failed"}
    pending_statuses = {"uploaded", "processing"}

    deadline = time.monotonic() + grace_seconds
    last_status = None

    while True:
        try:
            pending_document = (
                document_repository.collection.find_one(
                    {
                        "tenant_id": tenant_id,
                        "status": {
                            "$in": list(pending_statuses)
                        },
                    }
                )
            )
        except Exception as check_error:
            print(
                "WARNING: Could not verify document status:",
                check_error,
            )
            # Conservative: never delete what we cannot verify.
            return False

        if pending_document is None:
            print(
                "No in-flight Celery task found. "
                "Cleanup is safe."
            )
            return True

        current_status = pending_document.get("status")

        if current_status not in terminal_statuses:
            if current_status != last_status:
                print(
                    "Document is still",
                    current_status,
                    "- waiting for a terminal state "
                    f"(up to {grace_seconds}s)...",
                )
                last_status = current_status

        if time.monotonic() >= deadline:
            print(
                f"Gave up after {grace_seconds} seconds; "
                "the Celery task is still not terminal."
            )
            return False

        time.sleep(poll_interval)


def test_document_processing_e2e():

    print("=" * 70)
    print("       PERSONARAG - REAL DOCUMENT PROCESSING TEST")
    print("=" * 70)

    unique_id = uuid.uuid4().hex[:12]
    password = "PersonaRAG-Test-2026"
    email = f"processor_{unique_id}@example.com"

    user_repository = UserRepository()
    tenant_repository = TenantRepository()
    membership_repository = MembershipRepository()
    document_repository = DocumentRepository()
    content_repository = DocumentContentRepository()

    tenant_id = None
    document_id = None

    try:

        with TestClient(app) as client:

            # ==========================================
            # 1. REGISTER USER
            # ==========================================

            print("\n[1/7] Registering test user...")

            register_response = client.post(
                "/auth/register",
                json={
                    "email": email,
                    "password": password,
                    "full_name": "Processor Test",
                },
            )

            assert register_response.status_code == 201, (
                register_response.text
            )

            print("SUCCESS: User registered!")

            # ==========================================
            # 2. LOGIN
            # ==========================================

            print("\n[2/7] Authenticating test user...")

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

            headers = {
                "Authorization": f"Bearer {token}"
            }

            print("SUCCESS: User authenticated!")

            # ==========================================
            # 3. CREATE WORKSPACE
            # ==========================================

            print("\n[3/7] Creating test workspace...")

            workspace_response = client.post(
                "/tenants",
                headers=headers,
                json={
                    "name": f"Processing Workspace {unique_id}",
                    "description": (
                        "Real Celery document processing test"
                    ),
                },
            )

            assert workspace_response.status_code == 201, (
                workspace_response.text
            )

            tenant_id = workspace_response.json()["id"]

            endpoint = f"/tenants/{tenant_id}/documents"

            print("SUCCESS: Workspace created!")
            print("Tenant ID:", tenant_id)

            # ==========================================
            # 4. UPLOAD DOCUMENT
            # ==========================================

            print("\n[4/7] Uploading TXT document...")

            expected_text = (
                "PersonaRAG real asynchronous processing test. "
                "This text must be extracted by Celery "
                "and stored in MongoDB."
            )

            file_content = expected_text.encode("utf-8")

            upload_response = client.post(
                endpoint,
                headers=headers,
                files={
                    "file": (
                        "processing_test.txt",
                        file_content,
                        "text/plain",
                    )
                },
            )

            assert upload_response.status_code == 201, (
                upload_response.text
            )

            uploaded_document = upload_response.json()
            document_id = uploaded_document["id"]

            print("SUCCESS: Document uploaded!")
            print("Document ID:", document_id)
            print("Initial status:", uploaded_document["status"])

            # ==========================================
            # 5. WAIT FOR CELERY PROCESSING
            # ==========================================

            print("\n[5/7] Waiting for Celery processing...")

            max_wait_seconds = _read_polling_timeout()
            poll_interval = 2

            print(
                f"Polling timeout: {max_wait_seconds} seconds "
                "(set PERSONARAG_E2E_TIMEOUT to override)"
            )

            final_document = None
            start_time = time.monotonic()
            last_printed_status = None

            while time.monotonic() - start_time < max_wait_seconds:

                response = client.get(
                    f"{endpoint}/{document_id}",
                    headers=headers,
                )

                assert response.status_code == 200, (
                    response.text
                )

                final_document = response.json()
                current_status = final_document["status"]

                # Avoid printing the same status every two seconds.
                if current_status != last_printed_status:
                    print("Current status:", current_status)
                    last_printed_status = current_status

                if current_status == "processed":
                    break

                if current_status == "failed":
                    raise AssertionError(
                        "Celery processing failed.\n"
                        f"Document details: {final_document}"
                    )

                time.sleep(poll_interval)

            else:
                elapsed = round(
                    time.monotonic() - start_time,
                    2,
                )

                raise TimeoutError(
                    "Celery did not process the document within "
                    f"{max_wait_seconds} seconds.\n"
                    f"Elapsed time: {elapsed} seconds.\n"
                    f"Last document status: "
                    f"{final_document.get('status')}\n"
                    f"Document ID: {document_id}\n"
                    "Check the Celery worker logs."
                )

            assert final_document["status"] == "processed"

            print("SUCCESS: Celery processed the document!")

            # ==========================================
            # 6. VERIFY CONTENT IN MONGODB
            # ==========================================

            print(
                "\n[6/7] Verifying extracted and cleaned "
                "content in MongoDB..."
            )

            extracted_content = content_repository.get_content(
                document_id=document_id,
                tenant_id=tenant_id,
            )

            assert extracted_content is not None, (
                "Extracted content was not found in MongoDB."
            )

            # ------------------------------------------
            # Original extracted text
            # ------------------------------------------

            extracted_text = extracted_content.get("text")

            assert isinstance(extracted_text, str)
            assert expected_text in extracted_text, (
                "Expected text was not extracted correctly.\n"
                f"Extracted text: {extracted_text!r}"
            )

            assert extracted_content["document_id"] == document_id
            assert extracted_content["tenant_id"] == tenant_id

            print("SUCCESS: Original extracted text verified!")

            # ------------------------------------------
            # Original extracted pages
            # ------------------------------------------

            original_pages = extracted_content.get("pages")

            assert isinstance(original_pages, list)
            assert len(original_pages) >= 1

            print("SUCCESS: Original pages stored!")

            # ------------------------------------------
            # Cleaned text
            # ------------------------------------------

            cleaned_text = extracted_content.get("cleaned_text")

            assert isinstance(cleaned_text, str), (
                "Cleaned text was not found in MongoDB."
            )

            assert cleaned_text.strip() != "", (
                "Cleaned text is empty."
            )

            assert cleaned_text == cleaned_text.strip(), (
                "Cleaned text contains leading or trailing whitespace."
            )

            print("SUCCESS: Cleaned text stored and verified!")

            # ------------------------------------------
            # Cleaned pages
            # ------------------------------------------

            cleaned_pages = extracted_content.get("cleaned_pages")

            assert isinstance(cleaned_pages, list), (
                "Cleaned pages were not found in MongoDB."
            )

            assert len(cleaned_pages) >= 1

            assert all(
                isinstance(page.get("text"), str)
                for page in cleaned_pages
            )

            print("SUCCESS: Cleaned pages stored and verified!")

            # ------------------------------------------
            # Text profiling
            # ------------------------------------------

            profile = extracted_content.get("profile")

            assert isinstance(profile, dict), (
                "Text profile was not found in MongoDB."
            )

            assert profile.get("language") == "en", (
                f"Unexpected detected language: "
                f"{profile.get('language')}"
            )

            assert profile.get("word_count", 0) > 0
            assert profile.get("unique_word_count", 0) > 0

            assert 0 <= profile["lexical_diversity"] <= 1
            assert 0 <= profile["quality_score"] <= 100

            assert profile.get("page_count", 0) >= 1

            assert isinstance(
                profile.get("quality_issues"),
                list,
            )

            profile_pages = profile.get("pages")

            assert isinstance(profile_pages, list)
            assert len(profile_pages) >= 1

            print("SUCCESS: Text profile verified!")
            print("Detected language:", profile["language"])
            print("Word count:", profile["word_count"])
            print(
                "Unique words:",
                profile["unique_word_count"],
            )
            print(
                "Lexical diversity:",
                profile["lexical_diversity"],
            )
            print(
                "Quality score:",
                profile["quality_score"],
            )

            # ------------------------------------------
            # Document metadata
            # ------------------------------------------

            assert final_document.get("page_count", 0) >= 1

            print("SUCCESS: Document metadata updated!")

            # ------------------------------------------
            # Tenant isolation
            # ------------------------------------------

            wrong_tenant_content = content_repository.get_content(
                document_id=document_id,
                tenant_id="another-tenant-id",
            )

            assert wrong_tenant_content is None, (
                "Tenant isolation failure: another tenant "
                "can access this document content."
            )

            print(
                "SUCCESS: Extracted content tenant isolation verified!"
            )

            # ==========================================
            # 7. FINAL RESULT
            # ==========================================

            print("\n[7/7] Final verification...")

            print("Document ID:", document_id)
            print("Final status:", final_document["status"])
            print("Original text length:", len(extracted_text))
            print("Cleaned text length:", len(cleaned_text))
            print("Extracted page count:", len(original_pages))

            print("\n" + "=" * 70)
            print("ALL REAL DOCUMENT PROCESSING TESTS PASSED!")
            print("=" * 70)

    except BaseException as error:
        print("\n" + "=" * 70)
        print("DOCUMENT PROCESSING E2E TEST FAILED!")
        print("=" * 70)
        print("Error type:", type(error).__name__)
        print("Error:", error)
        raise

    finally:

        # ==========================================
        # SAFE CLEANUP GUARD
        # ==========================================
        # Never delete temporary data while the Celery task
        # may still be running or scheduled for a retry.

        cleanup_safe = True

        if document_id is not None and tenant_id is not None:
            print(
                "\nChecking whether the Celery task reached "
                "a terminal state..."
            )
            cleanup_safe = _await_terminal_status(
                document_repository,
                tenant_id,
            )

        if not cleanup_safe:
            print("\n" + "!" * 70)
            print("WARNING: CLEANUP SKIPPED!")
            print("!" * 70)
            print(
                "The Celery task has not reached a terminal state "
                "(processed/failed)."
            )
            print(
                "Deleting data now could corrupt an in-flight "
                "or retrying task."
            )
            print("Temporary test data was left in place:")
            print("  Email:      ", email)
            print("  Tenant ID:  ", tenant_id)
            print("  Document ID:", document_id)
            print(
                "Clean it up manually once processing finishes, "
                "or re-run this test later."
            )
        else:
            print("\nCleaning temporary test data...")

            # ==========================================
            # CLEAN DOCUMENT CONTENT AND FILES
            # ==========================================

            if tenant_id is not None:

                content_repository.collection.delete_many({
                    "tenant_id": tenant_id
                })

                stored_documents = document_repository.collection.find({
                    "tenant_id": tenant_id
                })

                for stored_document in stored_documents:

                    storage_path = stored_document.get("storage_path")

                    if storage_path:
                        try:
                            document_storage.delete_file(storage_path)
                        except Exception as cleanup_error:
                            print(
                                "WARNING: Could not delete stored file:",
                                cleanup_error,
                            )

                document_repository.collection.delete_many({
                    "tenant_id": tenant_id
                })

                tenant_directory = (
                    document_storage.root / tenant_id
                ).resolve()

                storage_root = document_storage.root.resolve()

                if (
                    tenant_directory.is_relative_to(storage_root)
                    and tenant_directory.exists()
                ):
                    shutil.rmtree(tenant_directory)

            # ==========================================
            # FIND TEST USER
            # ==========================================

            test_users = list(
                user_repository.collection.find({
                    "email": email
                })
            )

            user_ids = [
                user["_id"]
                for user in test_users
            ]

            # ==========================================
            # FIND TEST WORKSPACES
            # ==========================================

            test_tenants = list(
                tenant_repository.collection.find({
                    "created_by": {
                        "$in": [str(user_id) for user_id in user_ids]
                    }
                })
            )

            tenant_ids = [
                tenant["_id"]
                for tenant in test_tenants
            ]

            # Include the tenant created by this test, if found.
            if tenant_id is not None:
                from bson import ObjectId

                if ObjectId.is_valid(tenant_id):
                    object_tenant_id = ObjectId(tenant_id)

                    if object_tenant_id not in tenant_ids:
                        tenant_ids.append(object_tenant_id)

            # ==========================================
            # DELETE MEMBERSHIPS
            # ==========================================

            if user_ids or tenant_ids:

                membership_repository.collection.delete_many({
                    "$or": [
                        {"user_id": {"$in": user_ids}},
                        {"tenant_id": {"$in": tenant_ids}},
                    ]
                })

            # ==========================================
            # DELETE WORKSPACES
            # ==========================================

            if tenant_ids:

                tenant_repository.collection.delete_many({
                    "_id": {"$in": tenant_ids}
                })

            # ==========================================
            # DELETE TEST USER
            # ==========================================

            if user_ids:

                user_repository.collection.delete_many({
                    "_id": {"$in": user_ids}
                })

            print("SUCCESS: Temporary extracted content cleaned up!")
            print("SUCCESS: Temporary files cleaned up!")
            print("SUCCESS: Temporary documents cleaned up!")
            print("SUCCESS: Temporary memberships cleaned up!")
            print("SUCCESS: Temporary workspaces cleaned up!")
            print("SUCCESS: Temporary users cleaned up!")


if __name__ == "__main__":
    test_document_processing_e2e()
