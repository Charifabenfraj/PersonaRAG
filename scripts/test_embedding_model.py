
import numpy as np

from ai_engine.embeddings.embedding_model import EmbeddingModel


def run_tests():
    print("=" * 70)
    print("PERSONARAG - MINI LM EMBEDDING MODEL TESTS")
    print("=" * 70)

    print("\nInitializing embedding model...")

    embedder = EmbeddingModel(
        batch_size=16,
        device="cpu",
    )

    print("Model loaded successfully.")

    # Test 1: Configuration.
    print("\n[1/8] Checking configuration...")

    assert embedder.dimension == 384
    assert embedder.batch_size == 16
    assert embedder.device == "cpu"

    print("SUCCESS: Model configuration is correct.")

    # Test 2: Single embedding.
    print("\n[2/8] Testing single text embedding...")

    text = (
        "PersonaRAG is a personalized retrieval augmented "
        "generation platform."
    )

    embedding = embedder.encode(text)

    assert isinstance(embedding, list)
    assert len(embedding) == 384
    assert all(isinstance(value, float) for value in embedding)

    print("SUCCESS: Single embedding generated.")
    print("Embedding dimension:", len(embedding))

    # Test 3: Normalization.
    print("\n[3/8] Checking embedding normalization...")

    norm = np.linalg.norm(embedding)

    assert np.isclose(norm, 1.0, atol=1e-5)

    print("SUCCESS: Embedding is normalized.")
    print("Vector norm:", round(float(norm), 6))

    # Test 4: Batch embedding.
    print("\n[4/8] Testing batch embedding...")

    texts = [
        "Artificial intelligence improves automation.",
        "Machine learning identifies patterns in data.",
        "Football teams compete in international tournaments.",
    ]

    batch_embeddings = embedder.encode_batch(texts)

    assert len(batch_embeddings) == 3

    for vector in batch_embeddings:
        assert len(vector) == 384
        assert np.isclose(
            np.linalg.norm(vector),
            1.0,
            atol=1e-5,
        )

    print("SUCCESS: Three normalized embeddings generated.")

    # Test 5: Empty batch.
    print("\n[5/8] Testing empty batch...")

    assert embedder.encode_batch([]) == []

    print("SUCCESS: Empty batch handled correctly.")

    # Test 6: Invalid text.
    print("\n[6/8] Testing invalid text...")

    try:
        embedder.encode("")
        raise AssertionError("Empty text should be rejected.")
    except ValueError:
        print("SUCCESS: Empty text rejected.")

    try:
        embedder.encode_batch(["Valid text", "   "])
        raise AssertionError("Whitespace-only text should be rejected.")
    except ValueError:
        print("SUCCESS: Whitespace-only text rejected.")

    # Test 7: Invalid input type.
    print("\n[7/8] Testing invalid input types...")

    try:
        embedder.encode_batch("This is not a batch.")
        raise AssertionError("A single string should be rejected.")
    except TypeError:
        print("SUCCESS: Invalid batch input rejected.")

    try:
        embedder.encode_batch(["Valid text", 123])
        raise AssertionError("Non-string text should be rejected.")
    except TypeError:
        print("SUCCESS: Non-string batch item rejected.")

    # Test 8: Invalid configuration.
    print("\n[8/8] Testing invalid configuration...")

    try:
        EmbeddingModel(batch_size=0)
        raise AssertionError("Invalid batch size should be rejected.")
    except ValueError:
        print("SUCCESS: Invalid batch size rejected.")

    print("\n" + "=" * 70)
    print("ALL EMBEDDING MODEL TESTS PASSED!")
    print("=" * 70)


if __name__ == "__main__":
    run_tests()
