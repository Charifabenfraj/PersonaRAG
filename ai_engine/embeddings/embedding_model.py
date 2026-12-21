
from typing import Sequence

import numpy as np
from sentence_transformers import SentenceTransformer


class EmbeddingModel:
    """
    Generate normalized text embeddings using Sentence Transformers.

    Default model:
        sentence-transformers/all-MiniLM-L6-v2

    Output dimension:
        384
    """

    MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION = 384

    def __init__(
        self,
        model_name: str = MODEL_NAME,
        device: str = "cpu",
        batch_size: int = 32,
        normalize_embeddings: bool = True,
        model=None,
    ):
        # Validate model name.
        if not isinstance(model_name, str) or not model_name.strip():
            raise ValueError("model_name must be a non-empty string.")

        # Validate device.
        if not isinstance(device, str) or not device.strip():
            raise ValueError("device must be a non-empty string.")

        # Validate batch size.
        if (
            not isinstance(batch_size, int)
            or isinstance(batch_size, bool)
            or batch_size <= 0
        ):
            raise ValueError("batch_size must be a positive integer.")

        # Validate normalization option.
        if not isinstance(normalize_embeddings, bool):
            raise ValueError("normalize_embeddings must be a boolean.")

        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self.normalize_embeddings = normalize_embeddings

        # Load the model or reuse an injected model.
        self.model = model or SentenceTransformer(
            model_name,
            device=device,
        )

        # Verify the embedding dimension.
        dimension = self.model.get_embedding_dimension()

        if dimension != self.EMBEDDING_DIMENSION:
            raise ValueError(
                f"Expected {self.EMBEDDING_DIMENSION}-dimensional "
                f"embeddings, but received {dimension}."
            )

    @property
    def dimension(self) -> int:
        """Return the embedding dimension."""
        return self.EMBEDDING_DIMENSION

    def encode(self, text: str) -> list[float]:
        """
        Generate an embedding for a single text.

        Returns:
            A list containing 384 floating-point values.
        """

        embeddings = self.encode_batch([text])

        return embeddings[0]

    def encode_batch(
        self,
        texts: Sequence[str],
    ) -> list[list[float]]:
        """
        Generate embeddings for multiple texts.

        Empty input returns an empty list.
        Empty or whitespace-only texts are rejected.

        Returns:
            A list of 384-dimensional vectors.
        """

        if isinstance(texts, (str, bytes)):
            raise TypeError(
                "texts must be a sequence of strings, not a single string."
            )

        if not isinstance(texts, Sequence):
            raise TypeError("texts must be a sequence of strings.")

        if not texts:
            return []

        cleaned_texts = []

        for index, text in enumerate(texts):

            if not isinstance(text, str):
                raise TypeError(
                    f"Text at index {index} must be a string."
                )

            cleaned_text = text.strip()

            if not cleaned_text:
                raise ValueError(
                    f"Text at index {index} cannot be empty."
                )

            cleaned_texts.append(cleaned_text)

        # Generate embeddings in batches.
        embeddings = self.model.encode(
            cleaned_texts,
            batch_size=self.batch_size,
            convert_to_numpy=True,
            normalize_embeddings=self.normalize_embeddings,
            show_progress_bar=False,
        )

        embeddings = np.asarray(
            embeddings,
            dtype=np.float32,
        )

        # Verify output shape.
        expected_shape = (
            len(cleaned_texts),
            self.EMBEDDING_DIMENSION,
        )

        if embeddings.shape != expected_shape:
            raise ValueError(
                f"Invalid embedding shape: {embeddings.shape}. "
                f"Expected {expected_shape}."
            )

        # Reject NaN and infinite values.
        if not np.isfinite(embeddings).all():
            raise ValueError(
                "Embeddings contain NaN or infinite values."
            )

        # Normalize explicitly when requested.
        if self.normalize_embeddings:

            norms = np.linalg.norm(
                embeddings,
                axis=1,
                keepdims=True,
            )

            if np.any(norms <= 0):
                raise ValueError(
                    "Cannot normalize a zero-length embedding."
                )

            embeddings = embeddings / norms

        return embeddings.tolist()
