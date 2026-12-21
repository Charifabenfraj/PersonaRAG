
from ai_engine.chunking.semantic_chunker import SemanticChunker


def main():
    print("=" * 70)
    print("PERSONARAG - SEMANTIC CHUNKER TESTS")
    print("=" * 70)

    chunker = SemanticChunker()

    # TEST 1: Configuration
    print("\n[1/8] Checking configuration...")

    assert chunker.chunk_size == 200
    assert chunker.chunk_overlap == 30
    assert chunker.model.get_embedding_dimension() == 384

    print("SUCCESS: Chunk size = 200")
    print("SUCCESS: Overlap = 30")
    print("SUCCESS: Embedding dimension = 384")

    # TEST 2: Short text
    print("\n[2/8] Testing short text...")

    short_text = (
        "PersonaRAG processes documents. "
        "It uses artificial intelligence."
    )

    short_chunks = chunker.split_text(short_text)

    assert len(short_chunks) == 1
    assert chunker._token_count(short_chunks[0]) <= 200

    print("SUCCESS: Short text produces one valid chunk")

    # TEST 3: Empty text
    print("\n[3/8] Testing empty text...")

    assert chunker.split_text("") == []
    assert chunker.split_text("   ") == []

    print("SUCCESS: Empty text handled correctly")

    # TEST 4: Long text
    print("\n[4/8] Testing long text...")

    sentence = (
        "PersonaRAG processes documents using artificial "
        "intelligence and semantic retrieval. "
    )

    long_text = sentence * 150
    long_chunks = chunker.split_text(long_text)

    assert len(long_chunks) > 1

    print(f"SUCCESS: Long text split into {len(long_chunks)} chunks")

    # TEST 5: Maximum token limit
    print("\n[5/8] Checking maximum token limit...")

    token_counts = [
        chunker._token_count(chunk)
        for chunk in long_chunks
    ]

    for index, count in enumerate(token_counts):
        assert count <= 200, (
            f"Chunk {index} exceeds 200 tokens: {count}"
        )

    print(f"SUCCESS: Maximum chunk size = {max(token_counts)} tokens")

    # TEST 6: Multilingual text
    print("\n[6/8] Testing multilingual text...")

    multilingual_text = (
        "La plateforme analyse les documents intelligemment. "
        "Elle utilise des modèles de langage avancés. "
        "تقوم المنصة بتحليل المستندات باستخدام الذكاء الاصطناعي. "
        "وتحافظ على خصوصية بيانات المستخدمين. "
        "The system retrieves relevant information from documents. "
        "It generates answers using semantic search."
    )

    multilingual_chunks = chunker.split_text(multilingual_text)

    assert len(multilingual_chunks) >= 1

    for chunk in multilingual_chunks:
        assert chunker._token_count(chunk) <= 200

    print("SUCCESS: French, Arabic and English supported")

    # TEST 7: Page metadata
    print("\n[7/8] Testing page metadata...")

    pages = [
        {
            "number": 1,
            "text": (
                "Introduction to artificial intelligence. "
                "Machine learning is an important field."
            ),
        },
        {
            "number": 2,
            "text": (
                "Deep learning uses neural networks. "
                "It can analyze complex data."
            ),
        },
    ]

    chunks = chunker.chunk_pages(
        pages=pages,
        document_id="test-document-001",
        tenant_id="test-tenant-001",
        document_metadata={"filename": "test.pdf"},
    )

    assert len(chunks) >= 2

    for chunk in chunks:
        assert chunk.metadata["tenant_id"] == "test-tenant-001"
        assert chunk.metadata["document_id"] == "test-document-001"
        assert chunk.metadata["chunking_strategy"] == "semantic"
        assert len(chunk.metadata["source_pages"]) == 1
        assert chunk.metadata["document_metadata"]["filename"] == "test.pdf"
        assert chunker._token_count(chunk.text) <= 200

    print("SUCCESS: Tenant metadata preserved")
    print("SUCCESS: Document metadata preserved")
    print("SUCCESS: Page metadata preserved")
    print("SUCCESS: Semantic strategy recorded")

    # TEST 8: Invalid inputs
    print("\n[8/8] Testing invalid inputs...")

    try:
        chunker.split_text(None)
        raise AssertionError("None input should be rejected")
    except TypeError:
        pass

    try:
        SemanticChunker(chunk_size=0)
        raise AssertionError("Zero chunk size should be rejected")
    except ValueError:
        pass

    try:
        SemanticChunker(chunk_size=100, chunk_overlap=100)
        raise AssertionError("Invalid overlap should be rejected")
    except ValueError:
        pass

    print("SUCCESS: Invalid inputs rejected")

    print("\n" + "=" * 70)
    print("ALL SEMANTIC CHUNKER TESTS PASSED!")
    print("=" * 70)


if __name__ == "__main__":
    main()
