from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

import numpy as np


def _compute_rr(retrieved: List[str], relevant: List[str]) -> float:
    """
    Compute Reciprocal Rank (RR) for a single query.

    RR = 1 / rank_of_first_relevant, where rank is 1-indexed.
    If no relevant result is retrieved, RR = 0.0.

    Args:
        retrieved: List of chunk IDs retrieved (ordered by ranking).
        relevant: List of chunk IDs known to be relevant.

    Returns:
        Reciprocal rank value in [0, 1].
    """
    if not retrieved or not relevant:
        return 0.0

    relevant_set = set(relevant)
    for rank, chunk_id in enumerate(retrieved, start=1):
        if chunk_id in relevant_set:
            return 1.0 / rank

    # No relevant result found in retrieved list
    return 0.0


def mean_reciprocal_rank(
    retrieved_per_query: Dict[str, List[str]],
    relevant_per_query: Dict[str, List[str]],
) -> float:
    """
    Compute Mean Reciprocal Rank (MRR) across multiple queries.

    MRR = mean(RR_1, RR_2, ..., RR_n) where RR_i is the reciprocal rank
    for query i.

    Args:
        retrieved_per_query: Dict mapping query_id to list of retrieved chunk IDs (ordered).
        relevant_per_query: Dict mapping query_id to list of relevant chunk IDs.

    Returns:
        MRR score in [0, 1].
    """
    queries = set(retrieved_per_query.keys()) & set(relevant_per_query.keys())

    if not queries:
        return 0.0

    rr_scores = []
    for qid in queries:
        retrieved = retrieved_per_query.get(qid, [])
        relevant = relevant_per_query.get(qid, [])
        rr = _compute_rr(retrieved, relevant)
        rr_scores.append(rr)

    return sum(rr_scores) / len(rr_scores)


def _dcg_at_k(relevance_scores: List[float], k: int) -> float:
    """
    Compute Discounted Cumulative Gain at rank K.

    DCG@K = sum_{i=1}^{K} (2^{rel_i} - 1) / log2(i + 1)

    Where rel_i is the graded relevance score at position i.

    Args:
        relevance_scores: List of graded relevance scores (position i = i).
        k: The cutoff rank.

    Returns:
        DCG@K value.
    """
    if k <= 0 or not relevance_scores:
        return 0.0

    k = min(k, len(relevance_scores))
    dcg = 0.0
    for i in range(1, k + 1):
        rel = relevance_scores[i - 1]
        dcg += (2.0 ** rel - 1.0) / np.log2(i + 1.0)

    return dcg


def _ideal_dcg_at_k(relevance_scores: List[float], k: int) -> float:
    """
    Compute Ideal DCG@K (IDCG@K).

    IDCG@K = DCG@K computed on the ideal (sorted descending by relevance) ordering.

    Args:
        relevance_scores: List of graded relevance scores.
        k: The cutoff rank.

    Returns:
        IDCG@K value.
    """
    # Sort relevance scores in descending order for ideal ranking
    sorted_scores = sorted(relevance_scores, reverse=True)
    return _dcg_at_k(sorted_scores, k)


def ndcg_at_k(
    retrieved: List[str],
    relevance_scores: List[float],
    k: int,
) -> float:
    """
    Compute Normalized Discounted Cumulative Gain at rank K.

    NDCG@K = DCG@K / IDCG@K

    If IDCG@K = 0 (all relevance scores are 0 or none), NDCG@K = 1.0
    (perfect score when no relevant items exist).

    Args:
        retrieved: List of chunk IDs retrieved (ordered by ranking).
        relevance_scores: List of graded relevance scores corresponding to
            the retrieved list (same length as retrieved, or longer).
        k: The cutoff rank.

    Returns:
        NDCG@K score in [0, 1]. Returns 1.0 if no relevant items exist.
    """
    if k <= 0:
        return 1.0

    if not retrieved:
        return 1.0

    # Truncate relevance scores to k
    truncated_relevance = relevance_scores[:k]

    # Compute DCG@K
    dcg = _dcg_at_k(truncated_relevance, k)

    # Compute IDCG@K (ideal case)
    idcg = _ideal_dcg_at_k(relevance_scores, k)

    # Avoid division by zero
    if idcg == 0:
        # All relevance scores are 0, or none provided - treat as perfect
        return 1.0

    return dcg / idcg


def compute_ndcg_per_query(
    retrieved: List[str],
    graded_relevance: Dict[str, int],
    k: int = None,
) -> float:
    """
    Compute NDCG@K for a single query using graded relevance dict.

    Args:
        retrieved: List of chunk IDs retrieved (ordered by ranking).
        graded_relevance: Dict mapping chunk_id -> relevance grade (0, 1, 2, ...).
        k: Cutoff rank. Defaults to len(retrieved).

    Returns:
        NDCG@K score in [0, 1].
    """
    if k is None:
        k = len(retrieved)

    # Build relevance score list in retrieval order
    relevance_scores = [graded_relevance.get(chunk_id, 0) for chunk_id in retrieved]

    return ndcg_at_k(retrieved, relevance_scores, k)


def compute_mrr_for_dataset(
    retrieved_per_query: Dict[str, List[str]],
    relevant_per_query: Dict[str, List[str]],
) -> Dict[str, Any]:
    """
    Compute MRR for a dataset with per-query breakdown.

    Returns:
        Dict with:
        - 'mrr': overall MRR score
        - 'rr_per_query': {query_id: reciprocal_rank}
        - 'queries_evaluated': number of queries
        - 'queries_with_relevant': number of queries with at least one relevant chunk
        - 'queries_without_relevant': number of queries with no relevant chunk found
    """
    queries = set(retrieved_per_query.keys()) & set(relevant_per_query.keys())

    if not queries:
        return {
            "mrr": 0.0,
            "rr_per_query": {},
            "queries_evaluated": 0,
            "queries_with_relevant": 0,
            "queries_without_relevant": 0,
        }

    rr_per_query: Dict[str, float] = {}
    queries_with_relevant = 0
    queries_without_relevant = 0

    for qid in queries:
        retrieved = retrieved_per_query.get(qid, [])
        relevant = relevant_per_query.get(qid, [])
        rr = _compute_rr(retrieved, relevant)
        rr_per_query[qid] = rr

        if rr > 0:
            queries_with_relevant += 1
        else:
            queries_without_relevant += 1

    overall_mrr = sum(rr_per_query.values()) / len(rr_per_query)

    return {
        "mrr": round(overall_mrr, 4),
        "rr_per_query": rr_per_query,
        "queries_evaluated": len(queries),
        "queries_with_relevant": queries_with_relevant,
        "queries_without_relevant": queries_without_relevant,
    }


def compute_ndcg_for_dataset(
    retrieved_per_query: Dict[str, List[str]],
    graded_relevance_per_query: Dict[str, Dict[str, int]],
    k: int = 10,
) -> Dict[str, Any]:
    """
    Compute NDCG@K for a dataset.

    Args:
        retrieved_per_query: Dict mapping query_id to list of retrieved chunk IDs (ordered).
        graded_relevance_per_query: Dict mapping query_id to dict of chunk_id -> relevance grade.
        k: Cutoff rank. Defaults to 10.

    Returns:
        Dict with:
        - 'ndcg_at_k': mean NDCG@K across all queries
        - 'ndcg_per_query': {query_id: ndcg_score}
        - 'queries_evaluated': number of queries
        - 'per_query_breakdown': {query_id: {"ndcg": score, "retrieved": n, "relevant_count": m}}
    """
    queries = set(retrieved_per_query.keys()) & set(graded_relevance_per_query.keys())

    if not queries:
        return {
            "ndcg_at_k": 1.0,
            "ndcg_per_query": {},
            "queries_evaluated": 0,
            "per_query_breakdown": {},
        }

    ndcg_per_query: Dict[str, float] = {}
    per_query_breakdown: Dict[str, Dict[str, any]] = {}

    for qid in queries:
        retrieved = retrieved_per_query.get(qid, [])
        graded_rel = graded_relevance_per_query.get(qid, {})

        ndcg = compute_ndcg_per_query(retrieved, graded_rel, k=k)
        ndcg_per_query[qid] = ndcg

        # Build breakdown
        relevant_count = sum(1 for grade in graded_rel.values() if grade > 0)
        per_query_breakdown[qid] = {
            "ndcg": round(ndcg, 4),
            "retrieved": len(retrieved),
            "relevant_count": relevant_count,
        }

    mean_ndcg = sum(ndcg_per_query.values()) / len(ndcg_per_query)

    return {
        "ndcg_at_k": round(mean_ndcg, 4),
        "ndcg_per_query": ndcg_per_query,
        "queries_evaluated": len(queries),
        "per_query_breakdown": per_query_breakdown,
    }
