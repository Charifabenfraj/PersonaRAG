
import asyncio

from pathlib import Path
from io import BytesIO
from fastapi import UploadFile

from backend.app.core.storage import document_storage


async def main():

    print("=" * 60)
    print("   PERSONARAG - DOCUMENT STORAGE TEST")
    print("=" * 60)

    tenant_a = "test_tenant_storage_a"
    tenant_b = "test_tenant_storage_b"

    saved_path = None

    try:
        print("\n[1/4] Testing tenant directory isolation...")

        directory_a = document_storage.get_tenant_directory(tenant_a)
        directory_b = document_storage.get_tenant_directory(tenant_b)

        assert directory_a != directory_b
        assert directory_a.exists()
        assert directory_b.exists()

        print("SUCCESS: Separate tenant directories created!")

        print("\n[2/4] Testing document storage...")

        content = b"PersonaRAG document storage test."

        upload = UploadFile(
            filename="test_document.txt",
            file=BytesIO(content)
        )

        result = await document_storage.save_file(
            tenant_id=tenant_a,
            uploaded_file=upload
        )

        saved_path = Path(result["file_path"])

        assert saved_path.exists()
        assert saved_path.read_bytes() == content
        assert result["file_size"] == len(content)

        print("SUCCESS: Document saved correctly!")

        print("\n[3/4] Testing unique filenames...")

        upload_2 = UploadFile(
            filename="test_document.txt",
            file=BytesIO(content)
        )

        result_2 = await document_storage.save_file(
            tenant_id=tenant_a,
            uploaded_file=upload_2
        )

        second_path = Path(result_2["file_path"])

        assert saved_path != second_path
        assert second_path.exists()

        print("SUCCESS: Unique filenames generated!")

        print("\n[4/4] Testing safe file deletion...")

        deleted = document_storage.delete_file(str(saved_path))

        assert deleted is True
        assert not saved_path.exists()

        document_storage.delete_file(str(second_path))

        print("SUCCESS: File deletion works!")

        print("\n" + "=" * 60)
        print("ALL DOCUMENT STORAGE TESTS PASSED!")
        print("=" * 60)

    finally:
        if saved_path and saved_path.exists():
            document_storage.delete_file(str(saved_path))

        if "second_path" in locals() and second_path.exists():
            document_storage.delete_file(str(second_path))

        for tenant in (tenant_a, tenant_b):
            directory = document_storage.root / tenant

            if directory.exists():
                directory.rmdir()

        print("\nTemporary test files and folders cleaned up!")


if __name__ == "__main__":
    asyncio.run(main())
