from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

import numpy as np


def precision_at_k(retrieved: List[str], relevant: List[str], k: int) -> float:
    """
    Compute Precision@K.

    Precision@K = |retrieved_top_K ∩ relevant| / K

    Args:
        retrieved: List of chunk IDs retrieved (ordered by relevance ranking).
        relevant: List of chunk IDs known to be relevant.
        k: The cutoff rank.

    Returns:
        Precision@K score. Returns 0.0 if k <= 0 or retrieved is empty.
    """
    if k <= 0:
        return 0.0

    if not retrieved:
        return 0.0

    # Take top K retrieved chunks (deduplicate)
    retrieved_top_k = list(dict.fromkeys(retrieved[:k]))  # preserves order, removes dups

    # Compute intersection (using set for efficiency)
    relevant_set = set(relevant)
    retrieved_set = set(retrieved_top_k)
    intersection = relevant_set & retrieved_set

    return len(intersection) / k


def recall_at_k(retrieved: List[str], relevant: List[str], k: int) -> float:
    """
    Compute Recall@K.

    Recall@K = |retrieved_top_K ∩ relevant| / |relevant|

    Args:
        retrieved: List of chunk IDs retrieved (ordered by relevance ranking).
        relevant: List of chunk IDs known to be relevant.
        k: The cutoff rank.

    Returns:
        Recall@K score. Returns 1.0 if relevant is empty (no relevant to find).
        Returns 0.0 if k <= 0 or retrieved is empty.
    """
    if k <= 0:
        return 0.0

    if not retrieved:
        return 0.0

    # Take top K retrieved chunks (deduplicate)
    retrieved_top_k = list(dict.fromkeys(retrieved[:k]))

    # Get relevant set
    relevant_set = set(relevant)

    # If no relevant chunks defined, recall is 1.0 (nothing to miss)
    if not relevant_set:
        return 1.0

    # Compute intersection
    retrieved_set = set(retrieved_top_k)
    intersection = relevant_set & retrieved_set

    return len(intersection) / len(relevant_set)


def precision_recall_at_k(
    retrieved: List[str],
    relevant: List[str],
    k: int,
) -> Dict[str, float]:
    """
    Compute both Precision@K and Recall@K in one call.

    Returns dict with 'precision_at_k' and 'recall_at_k'.
    """
    return {
        "precision_at_k": precision_at_k(retrieved, relevant, k),
        "recall_at_k": recall_at_k(retrieved, relevant, k),
    }


def compute_all_precision_recall(
    retrieved_per_question: Dict[str, List[str]],
    relevant_per_question: Dict[str, List[str]],
    k_values: List[int] = None,
) -> Dict[str, Any]:
    """
    Compute Precision@K and Recall@K across multiple questions and K values.

    Args:
        retrieved_per_question: Dict mapping question_id to list of retrieved chunk IDs.
        relevant_per_question: Dict mapping question_id to list of relevant chunk IDs.
        k_values: List of K values to compute. Defaults to [1, 3, 5, 10].

    Returns:
        Dict with:
        - 'per_question': {question_id: {k: {precision, recall}}}
        - 'aggregated': {k: {"precision": mean, "recall": mean}}
        - 'per_category': {category: {k: {"precision": mean, "recall": mean}}}
        - 'per_difficulty': {difficulty: {k: {"precision": mean, "recall": mean}}}
        - 'per_language': {language: {k: {"precision": mean, "recall": mean}}}
    """
    if k_values is None:
        k_values = [1, 3, 5, 10]

    # Per-question results
    per_question: Dict[str, Dict[int, Dict[str, float]]] = {}
    all_retrieved_by_k: Dict[int, List[str]] = {k: [] for k in k_values}
    all_relevant_by_k: Dict[int, List[str]] = {k: [] for k in k_values}

    for question_id, retrieved in retrieved_per_question.items():
        relevant = relevant_per_question.get(question_id, [])
        per_k_results: Dict[int, Dict[str, float]] = {}
        for k in k_values:
            p = precision_at_k(retrieved, relevant, k)
            r = recall_at_k(retrieved, relevant, k)
            per_k_results[k] = {"precision": p, "recall": r}

            # Accumulate for aggregation
            all_retrieved_by_k[k].extend(retrieved[:k])
            all_relevant_by_k[k].extend(relevant)

        per_question[question_id] = per_k_results

    # Compute aggregated metrics
    aggregated: Dict[int, Dict[str, float]] = {}
    for k in k_values:
        precisions = []
        recalls = []
        for qid in per_question:
            if k in per_question[qid]:
                precisions.append(per_question[qid][k]["precision"])
                recalls.append(per_question[qid][k]["recall"])

        mean_precision = sum(precisions) / len(precisions) if precisions else 0.0
        mean_recall = sum(recalls) / len(recalls) if recalls else 0.0

        combined_retrieved = all_retrieved_by_k[k]
        combined_relevant = all_relevant_by_k[k]
        overall_precision = precision_at_k(combined_retrieved, combined_relevant, k)
        overall_recall = recall_at_k(combined_retrieved, combined_relevant, k)

        aggregated[k] = {
            "precision": round(mean_precision, 4),
            "recall": round(mean_recall, 4),
            "overall_precision": round(overall_precision, 4),
            "overall_recall": round(overall_recall, 4),
            "questions_evaluated": len(precisions),
        }

    return {
        "per_question": per_question,
        "aggregated": aggregated,
    }


def compute_metrics_for_dataset(
    dataset_cases: List[Dict[str, Any]],
    retrieved_per_case: Dict[str, List[str]],
    k_values: List[int] = None,
) -> Dict[str, Any]:
    """
    Compute Precision@K and Recall@K for a benchmark dataset.

    Args:
        dataset_cases: List of benchmark case dicts (from loader).
        retrieved_per_case: Dict mapping case_id to list of retrieved chunk IDs.
        k_values: List of K values. Defaults to [1, 3, 5, 10].

    Returns:
        Dict with computed metrics.
    """
    if k_values is None:
        k_values = [1, 3, 5, 10]

    retrieved_per_question: Dict[str, List[str]] = {}
    relevant_per_question: Dict[str, List[str]] = {}

    for case in dataset_cases:
        case_id = case.get("case_id", "")
        retrieved_per_question[case_id] = retrieved_per_case.get(case_id, [])
        relevant_per_question[case_id] = case.get("relevant_chunk_ids", [])

    return compute_all_precision_recall(retrieved_per_question, relevant_per_question, k_values)
