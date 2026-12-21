
class MetadataFilteringService:
    """
    Filter retrieved chunks using tenant, document and metadata constraints.

    Tenant isolation is mandatory: chunks without the expected tenant_id
    are always rejected.
    """

    def __init__(self):
        pass

    @staticmethod
    def _validate_non_negative_int(value, field_name):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
        ):
            raise ValueError(
                f"{field_name} must be a non-negative integer"
            )

    @staticmethod
    def _matches_metadata(actual, expected):
        """Recursively match expected metadata values."""

        if isinstance(expected, dict):
            if not isinstance(actual, dict):
                return False

            return all(
                key in actual
                and MetadataFilteringService._matches_metadata(
                    actual[key],
                    value,
                )
                for key, value in expected.items()
            )

        if isinstance(expected, list):
            return actual == expected

        return actual == expected

    def filter_chunks(
        self,
        chunks,
        tenant_id,
        document_id=None,
        chunking_strategy=None,
        source_pages=None,
        metadata_filters=None,
        min_token_count=None,
        max_token_count=None,
    ):
        """
        Filter chunks while enforcing strict tenant isolation.

        Args:
            chunks: Retrieved chunk dictionaries.
            tenant_id: Mandatory tenant identifier.
            document_id: Optional document identifier.
            chunking_strategy: Optional chunking strategy.
            source_pages: Optional list of accepted source page numbers.
            metadata_filters: Optional metadata constraints.
            min_token_count: Optional minimum token count.
            max_token_count: Optional maximum token count.

        Returns:
            A new list containing only matching chunks.
        """

        # Validate tenant scope
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("Tenant ID must be a non-empty string")

        tenant_id = tenant_id.strip()

        # Validate chunks
        if not isinstance(chunks, (list, tuple)):
            raise ValueError("Chunks must be a list or tuple")

        for chunk in chunks:
            if not isinstance(chunk, dict):
                raise ValueError("Every chunk must be a dictionary")

        # Validate optional document filter
        if document_id is not None:
            if not isinstance(document_id, str) or not document_id.strip():
                raise ValueError("Document ID must be a non-empty string")

            document_id = document_id.strip()

        # Validate chunking strategy
        if chunking_strategy is not None:
            if (
                not isinstance(chunking_strategy, str)
                or not chunking_strategy.strip()
            ):
                raise ValueError(
                    "Chunking strategy must be a non-empty string"
                )

            chunking_strategy = chunking_strategy.strip()

        # Validate source pages
        if source_pages is not None:
            if not isinstance(source_pages, (list, tuple)) or not source_pages:
                raise ValueError(
                    "Source pages must be a non-empty list or tuple"
                )

            for page in source_pages:
                if (
                    isinstance(page, bool)
                    or not isinstance(page, int)
                    or page < 0
                ):
                    raise ValueError(
                        "Source page numbers must be non-negative integers"
                    )

            source_pages = set(source_pages)

        # Validate metadata filters
        if metadata_filters is not None:
            if not isinstance(metadata_filters, dict):
                raise ValueError("Metadata filters must be a dictionary")

        # Validate token count limits
        if min_token_count is not None:
            self._validate_non_negative_int(
                min_token_count,
                "min_token_count",
            )

        if max_token_count is not None:
            self._validate_non_negative_int(
                max_token_count,
                "max_token_count",
            )

        if (
            min_token_count is not None
            and max_token_count is not None
            and min_token_count > max_token_count
        ):
            raise ValueError(
                "min_token_count cannot exceed max_token_count"
            )

        filtered = []

        for chunk in chunks:

            # Mandatory tenant isolation
            if chunk.get("tenant_id") != tenant_id:
                continue

            # Document filter
            if (
                document_id is not None
                and chunk.get("document_id") != document_id
            ):
                continue

            # Chunking strategy filter
            if (
                chunking_strategy is not None
                and chunk.get("chunking_strategy") != chunking_strategy
            ):
                continue

            # Source pages filter: at least one page must match
            if source_pages is not None:
                chunk_pages = chunk.get("source_pages", [])

                if not isinstance(chunk_pages, list):
                    continue

                if not source_pages.intersection(chunk_pages):
                    continue

            # Metadata filter
            if metadata_filters is not None:
                chunk_metadata = chunk.get("metadata", {})

                if not isinstance(chunk_metadata, dict):
                    continue

                if not self._matches_metadata(
                    chunk_metadata,
                    metadata_filters,
                ):
                    continue

            # Token count filters
            token_count = chunk.get("token_count", 0)

            if (
                isinstance(token_count, bool)
                or not isinstance(token_count, int)
                or token_count < 0
            ):
                continue

            if (
                min_token_count is not None
                and token_count < min_token_count
            ):
                continue

            if (
                max_token_count is not None
                and token_count > max_token_count
            ):
                continue

            filtered.append(chunk)

        return filtered
