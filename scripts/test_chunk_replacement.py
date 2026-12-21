
from datetime import datetime, timezone
from uuid import uuid4

from bson import ObjectId

from backend.app.repositories.chunk_repository import ChunkRepository


def make_chunk(chunk_id, index, text):
    return {
        "chunk_id": chunk_id,
        "chunk_index": index,
        "text": text,
        "token_count": len(text.split()),
        "source_pages": [1],
        "metadata": {
            "source_pages": [1],
            "token_count": len(text.split()),
        },
    }


def run_test():
    repository = ChunkRepository()

    document_id = str(ObjectId())
    tenant_id = f"test-tenant-{uuid4().hex}"
    other_tenant_id = f"other-tenant-{uuid4().hex}"

    print("=" * 65)
    print("PERSONARAG - CHUNK REPLACEMENT TESTS")
    print("=" * 65)

    try:
        # 1. Create initial chunks
        initial_chunks = [
            make_chunk("chunk-A", 0, "Initial content A"),
            make_chunk("chunk-B", 1, "Initial content B"),
        ]

        repository.replace_chunks(
            document_id,
            tenant_id,
            initial_chunks,
            "recursive",
        )

        initial = repository.get_chunks(document_id, tenant_id)
        assert len(initial) == 2
        print("[PASS] Initial chunks created")

        original_b = next(
            chunk for chunk in initial
            if chunk["chunk_id"] == "chunk-B"
        )
        original_b_created_at = original_b["created_at"]

        # 2. Create a chunk for another tenant
        repository.save_chunks(
            document_id,
            other_tenant_id,
            [make_chunk("other-chunk", 0, "Other tenant content")],
        )

        print("[PASS] Other tenant data created")

        # 3. Replace A and B with B and C
        replacement_chunks = [
            make_chunk("chunk-B", 0, "Updated content B"),
            make_chunk("chunk-C", 1, "New content C"),
        ]

        repository.replace_chunks(
            document_id,
            tenant_id,
            replacement_chunks,
            "semantic",
        )

        replaced = repository.get_chunks(document_id, tenant_id)
        replaced_ids = {chunk["chunk_id"] for chunk in replaced}

        assert len(replaced) == 2
        assert replaced_ids == {"chunk-B", "chunk-C"}
        print("[PASS] Old chunks replaced by new chunks")

        # 4. Verify creation date preservation
        updated_b = next(
            chunk for chunk in replaced
            if chunk["chunk_id"] == "chunk-B"
        )

        assert updated_b["created_at"] == original_b_created_at
        print("[PASS] Existing chunk created_at preserved")

        # 5. Verify updated content and strategy
        assert updated_b["text"] == "Updated content B"
        assert updated_b["chunking_strategy"] == "semantic"
        print("[PASS] Chunk content and strategy updated")

        # 6. Verify tenant isolation
        other_chunks = repository.get_chunks(
            document_id,
            other_tenant_id,
        )

        assert len(other_chunks) == 1
        assert other_chunks[0]["chunk_id"] == "other-chunk"
        assert other_chunks[0]["text"] == "Other tenant content"
        print("[PASS] Other tenant data remains untouched")

        # 7. Invalid input must not modify existing data
        try:
            repository.replace_chunks(
                document_id,
                tenant_id,
                [
                    make_chunk("duplicate", 0, "First"),
                    make_chunk("duplicate", 1, "Second"),
                ],
            )
            raise AssertionError("Duplicate chunk IDs were accepted")
        except ValueError:
            pass

        after_invalid = repository.get_chunks(document_id, tenant_id)
        assert len(after_invalid) == 2
        assert {c["chunk_id"] for c in after_invalid} == {
            "chunk-B",
            "chunk-C",
        }
        print("[PASS] Invalid input rejected without modifying data")

        print("-" * 65)
        print("RESULT: 7/7 TESTS PASSED")
        print("-" * 65)

    finally:
        repository.delete_chunks(document_id, tenant_id)
        repository.delete_chunks(document_id, other_tenant_id)
        print("Temporary test data cleaned up")


if __name__ == "__main__":
    run_test()
