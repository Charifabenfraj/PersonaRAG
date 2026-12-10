
from uuid import uuid4

from backend.app.repositories.document_repository import DocumentRepository


def main():
    print("=" * 60)
    print("PERSONARAG - DOCUMENT VERSIONING TEST")
    print("=" * 60)

    repository = DocumentRepository()

    tenant_id = f"version_test_{uuid4().hex}"
    other_tenant_id = f"other_tenant_{uuid4().hex}"

    version_1_id = None
    version_2_id = None

    try:
        print("\n[1/7] Creating the first document version...")

        version_1 = repository.create_document({
            "filename": "course.pdf",
            "original_filename": "course.pdf",
            "file_type": "pdf",
            "content_type": "application/pdf",
            "file_size": 1000,
            "tenant_id": tenant_id,
            "uploaded_by": "version_test_user",
            "storage_path": "version_test/course_v1.pdf",
        })

        version_1_id = version_1["id"]

        assert version_1["version"] == 1
        assert version_1["is_current"] is True
        assert version_1["previous_version_id"] is None
        assert version_1["document_group_id"]

        print("SUCCESS: Version 1 created!")

        print("\n[2/7] Creating the second document version...")

        version_2 = repository.create_new_version(
            previous_document_id=version_1_id,
            tenant_id=tenant_id,
            new_document_data={
                "filename": "course.pdf",
                "original_filename": "course_updated.pdf",
                "file_type": "pdf",
                "content_type": "application/pdf",
                "file_size": 1500,
                "uploaded_by": "version_test_user",
                "storage_path": "version_test/course_v2.pdf",
            },
        )

        version_2_id = version_2["id"]

        assert version_2["version"] == 2
        assert version_2["is_current"] is True
        assert version_2["previous_version_id"] == version_1_id
        assert (
            version_2["document_group_id"]
            == version_1["document_group_id"]
        )

        print("SUCCESS: Version 2 created!")

        print("\n[3/7] Verifying the previous version...")

        updated_version_1 = repository.get_document_by_id(
            version_1_id,
            tenant_id,
        )

        assert updated_version_1 is not None
        assert updated_version_1["version"] == 1
        assert updated_version_1["is_current"] is False

        print("SUCCESS: Version 1 preserved as historical version!")

        print("\n[4/7] Verifying complete version history...")

        versions = repository.get_document_versions(
            version_2_id,
            tenant_id,
        )

        assert len(versions) == 2
        assert versions[0]["version"] == 1
        assert versions[1]["version"] == 2

        print("SUCCESS: Both versions retrieved in order!")

        print("\n[5/7] Verifying current version retrieval...")

        current = repository.get_current_document(
            version_1_id,
            tenant_id,
        )

        assert current is not None
        assert current["id"] == version_2_id
        assert current["version"] == 2
        assert current["is_current"] is True

        print("SUCCESS: Current version correctly identified!")

        print("\n[6/7] Verifying tenant isolation...")

        unauthorized = repository.get_document_versions(
            version_2_id,
            other_tenant_id,
        )

        assert unauthorized == []

        try:
            repository.create_new_version(
                previous_document_id=version_1_id,
                tenant_id=other_tenant_id,
                new_document_data={
                    "filename": "unauthorized.pdf",
                    "original_filename": "unauthorized.pdf",
                    "file_type": "pdf",
                    "content_type": "application/pdf",
                    "file_size": 1000,
                    "uploaded_by": "unauthorized_user",
                    "storage_path": "unauthorized/file.pdf",
                },
            )
            raise AssertionError(
                "Cross-tenant version creation should be rejected"
            )
        except ValueError:
            pass

        print("SUCCESS: Cross-tenant version access rejected!")

        print("\n[7/7] Verifying historical version protection...")

        try:
            repository.create_new_version(
                previous_document_id=version_1_id,
                tenant_id=tenant_id,
                new_document_data={
                    "filename": "course.pdf",
                    "original_filename": "course_v3.pdf",
                    "file_type": "pdf",
                    "content_type": "application/pdf",
                    "file_size": 2000,
                    "uploaded_by": "version_test_user",
                    "storage_path": "version_test/course_v3.pdf",
                },
            )
            raise AssertionError(
                "Creating a version from an old version should fail"
            )
        except ValueError:
            pass

        print("SUCCESS: Historical version cannot create a new version!")

        print("\n" + "=" * 60)
        print("ALL DOCUMENT VERSIONING TESTS PASSED!")
        print("=" * 60)

    finally:
        if version_2_id:
            repository.delete_document(version_2_id, tenant_id)

        if version_1_id:
            repository.delete_document(version_1_id, tenant_id)

        print("\nTest documents cleaned up.")


if __name__ == "__main__":
    main()
