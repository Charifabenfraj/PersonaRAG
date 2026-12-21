
class RetrievalPipeline:
    """
    Orchestrates the complete retrieval workflow.

    Steps:
    1. Query understanding
    2. Query rewriting
    3. Hybrid retrieval
    4. Metadata filtering
    5. Cross-encoder reranking
    6. Context construction

    All services are injected to keep the pipeline testable.
    """

    def __init__(
        self,
        query_understanding,
        query_rewriter,
        hybrid_retrieval,
        metadata_filtering,
        reranker,
        context_constructor,
    ):
        services = {
            "query_understanding": query_understanding,
            "query_rewriter": query_rewriter,
            "hybrid_retrieval": hybrid_retrieval,
            "metadata_filtering": metadata_filtering,
            "reranker": reranker,
            "context_constructor": context_constructor,
        }

        for name, service in services.items():
            if service is None:
                raise ValueError(f"{name} is required")

        self.query_understanding = query_understanding
        self.query_rewriter = query_rewriter
        self.hybrid_retrieval = hybrid_retrieval
        self.metadata_filtering = metadata_filtering
        self.reranker = reranker
        self.context_constructor = context_constructor

    @staticmethod
    def _validate_positive_int(value, field_name):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value <= 0
        ):
            raise ValueError(
                f"{field_name} must be a positive integer"
            )

    def run(
        self,
        query,
        tenant_id,
        top_k=5,
        dense_top_k=None,
        sparse_top_k=None,
        document_id=None,
        chunking_strategy=None,
        source_pages=None,
        metadata_filters=None,
        min_token_count=None,
        max_token_count=None,
        max_context_tokens=None,
    ):
        """
        Execute the complete retrieval pipeline.

        Returns a dictionary containing:
        - query analysis
        - query rewriting
        - retrieved chunks
        - filtered chunks
        - reranked chunks
        - final context
        """

        # --------------------------------------------------
        # 1. Validate inputs
        # --------------------------------------------------

        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id must be a non-empty string")

        query = query.strip()
        tenant_id = tenant_id.strip()

        self._validate_positive_int(top_k, "top_k")

        if dense_top_k is not None:
            self._validate_positive_int(
                dense_top_k,
                "dense_top_k",
            )

        if sparse_top_k is not None:
            self._validate_positive_int(
                sparse_top_k,
                "sparse_top_k",
            )

        if max_context_tokens is not None:
            self._validate_positive_int(
                max_context_tokens,
                "max_context_tokens",
            )

        if document_id is not None:
            if (
                not isinstance(document_id, str)
                or not document_id.strip()
            ):
                raise ValueError(
                    "document_id must be a non-empty string"
                )

            document_id = document_id.strip()

        # --------------------------------------------------
        # 2. Query understanding
        # --------------------------------------------------

        analysis = self.query_understanding.analyze(query)

        analysis_data = analysis.to_dict()

        # --------------------------------------------------
        # 3. Skip retrieval for greetings
        # --------------------------------------------------

        if not analysis.search_required:
            empty_context = {
                "context": "",
                "chunks": [],
                "sources": [],
                "total_tokens": 0,
                "max_tokens": max_context_tokens,
            }

            return {
                "status": "skipped",
                "reason": "search_not_required",
                "tenant_id": tenant_id,
                "query": query,
                "analysis": analysis_data,
                "rewriting": None,
                "retrieval": {
                    "candidate_count": 0,
                    "filtered_count": 0,
                    "reranked_count": 0,
                },
                "candidate_chunks": [],
                "filtered_chunks": [],
                "reranked_chunks": [],
                "context": empty_context,
            }

        # --------------------------------------------------
        # 4. Query rewriting
        # --------------------------------------------------

        rewriting = self.query_rewriter.rewrite(
            query=query,
            language=analysis.language,
            main_topic=analysis.main_topic,
            intent=analysis.intent,
        )

        rewritten_query = rewriting.rewritten_query

        if not rewritten_query:
            rewritten_query = query

        # --------------------------------------------------
        # 5. Hybrid retrieval
        # --------------------------------------------------

        candidate_chunks = self.hybrid_retrieval.search(
            query=rewritten_query,
            tenant_id=tenant_id,
            top_k=top_k,
            dense_top_k=dense_top_k,
            sparse_top_k=sparse_top_k,
            document_id=document_id,
        )

        if not isinstance(candidate_chunks, list):
            raise ValueError(
                "Hybrid retrieval must return a list"
            )

        # --------------------------------------------------
        # 6. Metadata filtering
        # --------------------------------------------------

        filtered_chunks = self.metadata_filtering.filter_chunks(
            chunks=candidate_chunks,
            tenant_id=tenant_id,
            document_id=document_id,
            chunking_strategy=chunking_strategy,
            source_pages=source_pages,
            metadata_filters=metadata_filters,
            min_token_count=min_token_count,
            max_token_count=max_token_count,
        )

        # --------------------------------------------------
        # 7. Cross-Encoder reranking
        # --------------------------------------------------

        reranked_chunks = self.reranker.rerank(
            query=query,
            chunks=filtered_chunks,
            tenant_id=tenant_id,
            top_k=top_k,
            document_id=document_id,
        )

        # --------------------------------------------------
        # 8. Context construction
        # --------------------------------------------------

        context = self.context_constructor.build_context(
            chunks=reranked_chunks,
            tenant_id=tenant_id,
            max_tokens=max_context_tokens,
            document_id=document_id,
        )

        # --------------------------------------------------
        # 9. Return complete pipeline result
        # --------------------------------------------------

        return {
            "status": "completed",
            "tenant_id": tenant_id,
            "query": query,
            "rewritten_query": rewritten_query,
            "analysis": analysis_data,
            "rewriting": rewriting.to_dict(),
            "retrieval": {
                "candidate_count": len(candidate_chunks),
                "filtered_count": len(filtered_chunks),
                "reranked_count": len(reranked_chunks),
            },
            "candidate_chunks": candidate_chunks,
            "filtered_chunks": filtered_chunks,
            "reranked_chunks": reranked_chunks,
            "context": context,
        }
