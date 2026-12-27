"""
PersonaRAG - MRR and NDCG Evaluation.

Reuses ranked retrieval results from the Precision/Recall JSON report.
Does not re-run the retrieval pipeline.

Metric definitions (binary relevance):
- MRR   = mean(1 / rank_of_first_relevant)
- MRR@K = MRR truncated at cutoff K
- DCG@K = sum(rel_i / log2(i + 1))  for i = 1..K
- IDCG@K = DCG@K on the ideal (sorted-descending) relevance ordering
- NDCG@K = DCG@K / IDCG@K

insufficient_info cases are excluded from all standard averages.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_REPORT = (
    PROJECT_ROOT
    / "reports"
    / "precision_recall"
    / "precision_recall_20261226_103536.json"
)
OUTPUT_DIR = PROJECT_ROOT / "reports" / "mrr_ndcg"

K_VALUES = [1, 3, 5, 10]


# ---------------------------------------------------------------------------
# Metric helpers (explicit linear DCG, binary relevance)
# ---------------------------------------------------------------------------

def reciprocal_rank_at_k(
    retrieved: List[str],
    relevant: List[str],
    k: int,
) -> float:
    """RR@K = 1/rank of first relevant within top K, else 0."""
    if k <= 0 or not retrieved or not relevant:
        return 0.0
    relevant_set = set(relevant)
    for rank, chunk_id in enumerate(retrieved[:k], start=1):
        if chunk_id in relevant_set:
            return 1.0 / rank
    return 0.0


def dcg_at_k(relevance_scores: List[float], k: int) -> float:
    """DCG@K = sum(rel_i / log2(i + 1)) for i = 1..min(k, len)."""
    if k <= 0 or not relevance_scores:
        return 0.0
    k = min(k, len(relevance_scores))
    return sum(
        relevance_scores[i] / math.log2(i + 2)  # i is 0-indexed → rank i+1
        for i in range(k)
    )


def idcg_at_k(relevance_scores: List[float], k: int) -> float:
    """IDCG@K = DCG@K on the sorted-descending relevance ordering."""
    return dcg_at_k(sorted(relevance_scores, reverse=True), k)


def ndcg_at_k(
    retrieved: List[str],
    relevant: List[str],
    k: int,
) -> float:
    """NDCG@K with binary relevance. 1.0 when IDCG = 0."""
    if k <= 0:
        return 1.0
    if not retrieved:
        return 1.0

    relevant_set = set(relevant)
    rel_scores = [1.0 if cid in relevant_set else 0.0 for cid in retrieved[:k]]

    dcg = dcg_at_k(rel_scores, k)

    # IDCG uses the ideal ordering of *all* relevant chunks available
    ideal_scores = [1.0] * min(len(relevant), k)
    idcg = dcg_at_k(ideal_scores, k)

    if idcg == 0:
        return 1.0
    return dcg / idcg


# ---------------------------------------------------------------------------
# Unit validation with manually constructed examples
# ---------------------------------------------------------------------------

def validate_with_manual_examples() -> List[Dict[str, Any]]:
    """Run small hand-computed examples before the real evaluation."""
    tests = []

    # --- MRR tests ---
    # retrieved = [rel, non], relevant = [rel] → first relevant at rank 1 → RR = 1
    rr = reciprocal_rank_at_k(["a", "b"], ["a"], k=3)
    tests.append({
        "name": "MRR: first relevant at rank 1",
        "expected": 1.0, "actual": round(rr, 6), "pass": abs(rr - 1.0) < 1e-9,
    })

    # retrieved = [non, rel], relevant = [rel] → rank 2 → RR = 0.5
    rr = reciprocal_rank_at_k(["a", "b"], ["b"], k=3)
    tests.append({
        "name": "MRR: first relevant at rank 2",
        "expected": 0.5, "actual": round(rr, 6), "pass": abs(rr - 0.5) < 1e-9,
    })

    # MRR@1 with relevant only at rank 2 → 0
    rr = reciprocal_rank_at_k(["a", "b"], ["b"], k=1)
    tests.append({
        "name": "MRR@1: relevant at rank 2 (truncated)",
        "expected": 0.0, "actual": round(rr, 6), "pass": abs(rr - 0.0) < 1e-9,
    })

    # no relevant → 0
    rr = reciprocal_rank_at_k(["a", "b"], ["z"], k=3)
    tests.append({
        "name": "MRR: no relevant found",
        "expected": 0.0, "actual": round(rr, 6), "pass": abs(rr - 0.0) < 1e-9,
    })

    # --- NDCG tests ---
    # retrieved = [rel, non], relevant = [rel], k=2
    # DCG  = 1/log2(2) + 0 = 1.0
    # IDCG = 1/log2(2)     = 1.0  → NDCG = 1.0
    nd = ndcg_at_k(["a", "b"], ["a"], k=2)
    tests.append({
        "name": "NDCG@2: relevant first",
        "expected": 1.0, "actual": round(nd, 6), "pass": abs(nd - 1.0) < 1e-9,
    })

    # retrieved = [non, rel], relevant = [rel], k=2
    # DCG  = 0 + 1/log2(3) = 0.6309
    # IDCG = 1/log2(2)     = 1.0     → NDCG = 0.6309
    nd = ndcg_at_k(["a", "b"], ["b"], k=2)
    expected = 1.0 / math.log2(3)
    tests.append({
        "name": "NDCG@2: relevant second",
        "expected": round(expected, 6), "actual": round(nd, 6),
        "pass": abs(nd - expected) < 1e-9,
    })

    # NDCG@1 with relevant at rank 2 → DCG=0, IDCG=1 → 0
    nd = ndcg_at_k(["a", "b"], ["b"], k=1)
    tests.append({
        "name": "NDCG@1: relevant at rank 2 (truncated)",
        "expected": 0.0, "actual": round(nd, 6), "pass": abs(nd - 0.0) < 1e-9,
    })

    # two relevant, both retrieved in ideal order, k=2 → 1.0
    nd = ndcg_at_k(["a", "b"], ["a", "b"], k=2)
    tests.append({
        "name": "NDCG@2: two relevant ideal order",
        "expected": 1.0, "actual": round(nd, 6), "pass": abs(nd - 1.0) < 1e-9,
    })

    # no relevant → IDCG = 0 → 1.0
    nd = ndcg_at_k(["a", "b"], [], k=2)
    tests.append({
        "name": "NDCG: no relevant chunks",
        "expected": 1.0, "actual": round(nd, 6), "pass": abs(nd - 1.0) < 1e-9,
    })

    return tests


# ---------------------------------------------------------------------------
# Main evaluation
# ---------------------------------------------------------------------------

def main():
    print("\n========== 1. UNIT VALIDATION ==========")
    tests = validate_with_manual_examples()
    all_passed = True
    for t in tests:
        status = "PASS" if t["pass"] else "FAIL"
        if not t["pass"]:
            all_passed = False
        print(f"  [{status}] {t['name']}: expected={t['expected']}, actual={t['actual']}")

    if not all_passed:
        raise RuntimeError("Unit validation failed. Aborting evaluation.")

    print("\n========== 2. LOAD PRECISION/RECALL REPORT ==========")

    if not INPUT_REPORT.exists():
        raise FileNotFoundError(f"Input report not found: {INPUT_REPORT}")

    with INPUT_REPORT.open("r", encoding="utf-8") as f:
        pr_report = json.load(f)

    source_results = pr_report.get("results", [])
    print(f"Loaded {len(source_results)} results from {INPUT_REPORT.name}")

    print("\n========== 3. COMPUTE MRR AND NDCG ==========")

    per_case = []
    evaluable = []
    excluded = []
    failed = []

    for record in source_results:
        case_id = record["case_id"]
        retrieved = record.get("retrieved_chunk_ids", [])
        relevant = record.get("relevant_chunk_ids", [])
        is_insufficient = record.get("is_insufficient_info", False)
        error = record.get("error")

        entry = {
            "case_id": case_id,
            "tenant_id": record.get("tenant_id"),
            "category": record.get("category"),
            "difficulty": record.get("difficulty"),
            "question": record.get("question"),
            "is_insufficient_info": is_insufficient,
            "retrieved_chunk_ids": retrieved,
            "relevant_chunk_ids": relevant,
            "retrieved_count": len(retrieved),
            "relevant_count": len(relevant),
            "mrr_at_k": {},
            "ndcg_at_k": {},
            "first_relevant_rank": None,
            "error": error,
        }

        if error:
            failed.append(entry)
            per_case.append(entry)
            print(f"  [ERROR] {case_id}: {error}")
            continue

        if is_insufficient:
            excluded.append(entry)
            per_case.append(entry)
            print(f"  [EXCLUDED] {case_id} (insufficient_info)")
            continue

        # First relevant rank (for MRR)
        relevant_set = set(relevant)
        first_rank = None
        for rank, cid in enumerate(retrieved, start=1):
            if cid in relevant_set:
                first_rank = rank
                break
        entry["first_relevant_rank"] = first_rank

        # MRR@K and NDCG@K for each K
        for k in K_VALUES:
            rr = reciprocal_rank_at_k(retrieved, relevant, k)
            nd = ndcg_at_k(retrieved, relevant, k)
            entry["mrr_at_k"][f"mrr_at_{k}"] = round(rr, 4)
            entry["ndcg_at_k"][f"ndcg_at_{k}"] = round(nd, 4)

        evaluable.append(entry)
        per_case.append(entry)

        mrr1 = entry["mrr_at_k"].get("mrr_at_1", 0)
        ndcg1 = entry["ndcg_at_k"].get("ndcg_at_1", 0)
        print(
            f"  {case_id}: first_relevant_rank={first_rank}, "
            f"MRR@1={mrr1}, NDCG@1={ndcg1}"
        )

    print(f"\n  Evaluable: {len(evaluable)}")
    print(f"  Excluded (insufficient_info): {len(excluded)}")
    print(f"  Failed: {len(failed)}")

    print("\n========== 4. MACRO AVERAGES ==========")

    macro: Dict[str, Optional[float]] = {}
    for k in K_VALUES:
        mrr_vals = [e["mrr_at_k"][f"mrr_at_{k}"] for e in evaluable]
        ndcg_vals = [e["ndcg_at_k"][f"ndcg_at_{k}"] for e in evaluable]

        macro[f"mrr_at_{k}"] = (
            round(statistics.mean(mrr_vals), 4) if mrr_vals else None
        )
        macro[f"ndcg_at_{k}"] = (
            round(statistics.mean(ndcg_vals), 4) if ndcg_vals else None
        )

    for k in K_VALUES:
        print(f"  MRR@{k}   = {macro[f'mrr_at_{k}']}")
        print(f"  NDCG@{k} = {macro[f'ndcg_at_{k}']}")

    # Overall MRR (standard, no cutoff) using all retrieved
    mrr_vals = []
    for e in evaluable:
        rr = reciprocal_rank_at_k(
            e["retrieved_chunk_ids"],
            e["relevant_chunk_ids"],
            k=len(e["retrieved_chunk_ids"]) or 1,
        )
        mrr_vals.append(rr)
    overall_mrr = round(statistics.mean(mrr_vals), 4) if mrr_vals else None
    macro["overall_mrr"] = overall_mrr
    print(f"  Overall MRR (no cutoff) = {overall_mrr}")

    print("\n========== 5. SAVE REPORTS ==========")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    json_path = OUTPUT_DIR / f"mrr_ndcg_{timestamp}.json"
    csv_path = OUTPUT_DIR / f"mrr_ndcg_{timestamp}.csv"

    report = {
        "evaluation": "MRR and NDCG",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source_report": str(INPUT_REPORT),
        "retrieval_reused": True,
        "metric_definitions": {
            "mrr": "mean(1 / rank_of_first_relevant)",
            "mrr_at_k": "MRR truncated at cutoff K",
            "dcg_at_k": "sum(rel_i / log2(i + 1)) for i=1..K",
            "idcg_at_k": "DCG@K on ideal sorted-descending ordering",
            "ndcg_at_k": "DCG@K / IDCG@K",
            "relevance": "binary (1 if chunk_id in relevant_chunk_ids, else 0)",
        },
        "k_values": K_VALUES,
        "unit_validation": {
            "all_passed": all_passed,
            "tests": tests,
        },
        "statistics": {
            "total_cases": len(source_results),
            "evaluable_cases": len(evaluable),
            "excluded_insufficient_info": len(excluded),
            "failed_cases": len(failed),
        },
        "macro_averages": macro,
        "per_case_results": per_case,
    }

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    # CSV
    csv_fields = [
        "case_id", "tenant_id", "category", "difficulty",
        "is_insufficient_info", "first_relevant_rank",
        "retrieved_count", "relevant_count",
        "mrr_at_1", "mrr_at_3", "mrr_at_5", "mrr_at_10",
        "ndcg_at_1", "ndcg_at_3", "ndcg_at_5", "ndcg_at_10",
        "error",
    ]

    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for e in per_case:
            row = {
                "case_id": e["case_id"],
                "tenant_id": e["tenant_id"],
                "category": e["category"],
                "difficulty": e["difficulty"],
                "is_insufficient_info": e["is_insufficient_info"],
                "first_relevant_rank": e["first_relevant_rank"],
                "retrieved_count": e["retrieved_count"],
                "relevant_count": e["relevant_count"],
                "error": e["error"] or "",
            }
            row.update(e["mrr_at_k"])
            row.update(e["ndcg_at_k"])
            writer.writerow(row)

    print(f"  JSON report: {json_path}")
    print(f"  CSV report:  {csv_path}")

    if failed:
        raise RuntimeError(
            f"{len(failed)} cases failed. Report saved but evaluation incomplete."
        )

    print("\nEVALUATION COMPLETED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
