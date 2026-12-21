from ai_engine.chunking import RecursiveChunker


def main():
    print("=" * 65)
    print("PERSONARAG - RECURSIVE CHUNKER TESTS")
    print("=" * 65)

    chunker = RecursiveChunker()

    # TEST 1: Default configuration
    print("\n[1/7] Checking default configuration...")

    assert chunker.chunk_size == 200
    assert chunker.chunk_overlap == 30

    print("SUCCESS: Chunk size = 200 tokens")
    print("SUCCESS: Overlap = 30 tokens")

    # TEST 2: Short text
    print("\n[2/7] Testing short text...")

    short_text = "PersonaRAG is a multi-tenant RAG platform."

    short_chunks = chunker.split_text(short_text)

    assert len(short_chunks) == 1
    assert short_chunks[0] == short_text

    print("SUCCESS: Short text remains in one chunk")

    # TEST 3: Long text
    print("\n[3/7] Testing long text...")

    sentence = (
        "PersonaRAG processes documents using artificial "
        "intelligence and semantic retrieval. "
    )

    long_text = sentence * 150
    long_chunks = chunker.split_text(long_text)

    assert len(long_chunks) > 1

    print(f"SUCCESS: Long text split into {len(long_chunks)} chunks")

    # TEST 4: Maximum token limit
    print("\n[4/7] Checking maximum token limit...")

    token_counts = [
        chunker._token_count(chunk)
        for chunk in long_chunks
    ]

    for index, count in enumerate(token_counts):
        assert count <= chunker.chunk_size, (
            f"Chunk {index} contains {count} tokens."
        )

    print(f"SUCCESS: Maximum chunk size = {max(token_counts)} tokens")
    print("SUCCESS: No chunk exceeds 200 tokens")

    # TEST 5: Overlap
    print("\n[5/7] Checking overlap between chunks...")

    overlap_found = False

    for previous, current in zip(
        long_chunks,
        long_chunks[1:],
    ):
        previous_tokens = chunker.tokenizer.encode(
            previous,
            add_special_tokens=False,
        )

        current_tokens = chunker.tokenizer.encode(
            current,
            add_special_tokens=False,
        )

        max_overlap = min(
            chunker.chunk_overlap,
            len(previous_tokens),
            len(current_tokens),
        )

        for size in range(max_overlap, 0, -1):
            if previous_tokens[-size:] == current_tokens[:size]:
                overlap_found = True
                break

    assert overlap_found, "No token overlap detected."

    print("SUCCESS: Token overlap detected between chunks")

    # TEST 6: Page metadata and tenant isolation
    print("\n[6/7] Testing page metadata...")

    pages = [
        {
            "number": 1,
            "text": sentence * 80,
        },
        {
            "number": 2,
            "text": "This is the content of page two.",
        },
    ]

    chunks = chunker.chunk_pages(
        pages=pages,
        document_id="test-document-001",
        tenant_id="test-tenant-001",
        document_metadata={"filename": "test.txt"},
    )

    assert len(chunks) > 1

    for chunk in chunks:
        assert chunk.metadata["tenant_id"] == "test-tenant-001"
        assert chunk.metadata["document_id"] == "test-document-001"
        assert chunk.metadata["chunk_index"] == chunk.index
        assert len(chunk.metadata["source_pages"]) == 1
        assert chunk.metadata["start_page"] == chunk.metadata["end_page"]
        assert chunk.metadata["document_metadata"]["filename"] == "test.txt"

        assert chunker._token_count(chunk.text) <= 200

    page_numbers = {
        chunk.metadata["source_pages"][0]
        for chunk in chunks
    }

    assert page_numbers == {1, 2}

    print("SUCCESS: Tenant and document metadata preserved")
    print("SUCCESS: Source page numbers preserved")
    print("SUCCESS: Document metadata preserved")

    # TEST 7: Empty text and invalid configuration
    print("\n[7/7] Testing edge cases...")

    assert chunker.split_text("") == []
    assert chunker.split_text("   ") == []

    try:
        RecursiveChunker(chunk_size=200, chunk_overlap=200)
        raise AssertionError("Invalid overlap was accepted.")
    except ValueError:
        pass

    try:
        RecursiveChunker(chunk_size=0)
        raise AssertionError("Invalid chunk size was accepted.")
    except ValueError:
        pass

    print("SUCCESS: Empty text handled")
    print("SUCCESS: Invalid configuration rejected")

    print("\n" + "=" * 65)
    print("ALL RECURSIVE CHUNKER TESTS PASSED!")
    print("=" * 65)


if __name__ == "__main__":
    main()
