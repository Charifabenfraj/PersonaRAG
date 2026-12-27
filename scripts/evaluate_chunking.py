"""
PersonaRAG - Chunking Experiments.

Compares chunking configurations on the benchmark source document:
- 100 tokens / 20 overlap
- 200 tokens / 30 overlap (production default)
- 300 tokens / 50 overlap
- 500 tokens / 75 overlap

For each configuration:
1. Chunks the cleaned source document with RecursiveChunker.
2. Computes chunk statistics (count, token distribution).
3. Runs offline retrieval evaluation using in-memory embeddings
   (SentenceTransformer, cosine similarity) - NO Qdrant/MongoDB writes.
4. Maps benchmark relevance via relevant_passages (chunk IDs differ per config).

insufficient_info cases are excluded from standard macro averages.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DOCUMENT = PROJECT_ROOT / "test_data" / "personarag_indexing_test.txt"
BENCHMARK_PATH = PROJECT_ROOT / "data" / "benchmarks.jsonl"
OUTPUT_DIR = PROJECT_ROOT / "reports" / "chunking_experiments"

K_VALUES = [1, 3, 5, 10]

CONFIGS = [
    {"chunk_size": 100, "chunk_overlap": 20},
    {"chunk_size": 200, "chunk_overlap": 30},
    {"chunk_size": 300, "chunk_overlap": 50},
    {"chunk_size": 500, "chunk_overlap": 75},
]

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
CHAR_NGRAM_SIZE = 5
PASSAGE_COVERAGE_THRESHOLD = 0.4


# ---------------------------------------------------------------------------
# Relevance mapping (passage-based, config-independent)
# ---------------------------------------------------------------------------

def _normalize_ws(text: str) -> str:
    """Collapse all whitespace runs to single spaces and strip."""
    return " ".join(text.split())


def _char_ngrams(text: str, n: int = CHAR_NGRAM_SIZE) -> set:
    """Character n-gram set from whitespace-normalized text."""
    compact = text.replace(" ", "_")
    if len(compact) < n:
        return {compact} if compact else set()
    return {compact[i : i + n] for i in range(len(compact) - n + 1)}


def passage_coverage(passage: str, chunk: str) -> float:
    """
    Fraction of the passage's character n-grams present in the chunk.
    1.0 = passage fully inside chunk; ~0.0 = no overlap.
    """
    p_norm = _normalize_ws(passage)
    c_norm = _normalize_ws(chunk)
    if not p_norm or not c_norm:
        return 0.0
    p_grams = _char_ngrams(p_norm)
    c_grams = _char_ngrams(c_norm)
    if not p_grams:
        return 0.0
    return len(p_grams & c_grams) / len(p_grams)


def chunk_is_relevant(
    chunk_text: str,
    relevant_passages: List[str],
    threshold: float = PASSAGE_COVERAGE_THRESHOLD,
) -> bool:
    """True if the chunk contains (or substantially overlaps) any relevant passage."""
    c_norm = _normalize_ws(chunk_text)
    for passage in relevant_passages:
        p_norm = _normalize_ws(passage)
        if not p_norm:
            continue
        # Primary: exact substring (passage fully inside chunk)
        if p_norm in c_norm:
            return True
        # Fallback: n-gram coverage for passages split across chunk boundaries
        if passage_coverage(passage, chunk_text) >= threshold:
            return True
    return False


# ---------------------------------------------------------------------------
# Metric helpers
# ---------------------------------------------------------------------------

def precision_at_k(retrieved_flags: List[bool], k: int) -> float:
    """P@K = relevant-in-top-K / K (denominator fixed at K)."""
    if k <= 0:
        return 0.0
    hits = sum(1 for flag in retrieved_flags[:k] if flag)
    return hits / k


def recall_at_k(retrieved_flags: List[bool], relevant_total: int, k: int) -> float:
    """R@K = relevant-in-top-K / total_relevant."""
    if k <= 0 or relevant_total == 0:
        return 0.0
    hits = sum(1 for flag in retrieved_flags[:k] if flag)
    return hits / relevant_total


def reciprocal_rank(retrieved_flags: List[bool]) -> float:
    """RR = 1/rank of first relevant, else 0."""
    for rank, flag in enumerate(retrieved_flags, start=1):
        if flag:
            return 1.0 / rank
    return 0.0


def dcg_at_k(relevance_scores: List[float], k: int) -> float:
    """DCG@K = sum(rel_i / log2(i + 1)) for i = 1..min(k, len)."""
    if k <= 0 or not relevance_scores:
        return 0.0
    k = min(k, len(relevance_scores))
    return sum(
        relevance_scores[i] / math.log2(i + 2)
        for i in range(k)
    )


def ndcg_at_k(retrieved_flags: List[bool], relevant_total: int, k: int) -> float:
    """NDCG@K with binary relevance. 1.0 when IDCG = 0."""
    if k <= 0:
        return 1.0
    rel_scores = [1.0 if flag else 0.0 for flag in retrieved_flags[:k]]
    dcg = dcg_at_k(rel_scores, k)
    ideal = [1.0] * min(relevant_total, k)
    idcg = dcg_at_k(ideal, k)
    if idcg == 0:
        return 1.0
    return dcg / idcg


# ---------------------------------------------------------------------------
# Chunk statistics
# ---------------------------------------------------------------------------

def compute_chunk_statistics(
    chunks: List[str],
    token_counter,
) -> Dict[str, Any]:
    """Token/char statistics for a list of chunk texts."""
    token_counts = [token_counter(c) for c in chunks]
    char_counts = [len(c) for c in chunks]
    return {
        "num_chunks": len(chunks),
        "token_counts": token_counts,
        "char_counts": char_counts,
        "avg_tokens": round(statistics.mean(token_counts), 2) if token_counts else 0,
        "min_tokens": min(token_counts) if token_counts else 0,
        "max_tokens": max(token_counts) if token_counts else 0,
        "total_tokens": sum(token_counts),
        "avg_chars": round(statistics.mean(char_counts), 2) if char_counts else 0,
    }


# ---------------------------------------------------------------------------
# Unit validation with manually constructed examples
# ---------------------------------------------------------------------------

def validate_with_manual_examples() -> List[Dict[str, Any]]:
    """Hand-computed examples for metrics and relevance mapping."""
    tests = []

    # --- P@K ---
    flags = [True, False, True, False]
    p1 = precision_at_k(flags, 1)
    tests.append({"name": "P@1: hit at rank 1", "expected": 1.0,
                  "actual": round(p1, 6), "pass": abs(p1 - 1.0) < 1e-9})
    p3 = precision_at_k(flags, 3)
    tests.append({"name": "P@3: 2 hits / 3", "expected": round(2 / 3, 6),
                  "actual": round(p3, 6), "pass": abs(p3 - 2 / 3) < 1e-9})
    p10 = precision_at_k(flags, 10)
    tests.append({"name": "P@10: 2 hits / 10 (fixed denominator)",
                  "expected": 0.2, "actual": round(p10, 6),
                  "pass": abs(p10 - 0.2) < 1e-9})

    # --- R@K ---
    r1 = recall_at_k(flags, relevant_total=2, k=1)
    tests.append({"name": "R@1: 1 of 2 relevant", "expected": 0.5,
                  "actual": round(r1, 6), "pass": abs(r1 - 0.5) < 1e-9})
    r3 = recall_at_k(flags, relevant_total=2, k=3)
    tests.append({"name": "R@3: 2 of 2 relevant", "expected": 1.0,
                  "actual": round(r3, 6), "pass": abs(r3 - 1.0) < 1e-9})

    # --- RR ---
    rr = reciprocal_rank([False, True, False])
    tests.append({"name": "RR: first relevant at rank 2", "expected": 0.5,
                  "actual": round(rr, 6), "pass": abs(rr - 0.5) < 1e-9})
    rr0 = reciprocal_rank([False, False])
    tests.append({"name": "RR: no relevant", "expected": 0.0,
                  "actual": round(rr0, 6), "pass": abs(rr0 - 0.0) < 1e-9})

    # --- NDCG ---
    # retrieved [True, False], relevant_total=1, k=2
    # DCG = 1/log2(2) = 1.0; IDCG = 1/log2(2) = 1.0 → 1.0
    nd1 = ndcg_at_k([True, False], relevant_total=1, k=2)
    tests.append({"name": "NDCG@2: relevant first", "expected": 1.0,
                  "actual": round(nd1, 6), "pass": abs(nd1 - 1.0) < 1e-9})
    # retrieved [False, True], relevant_total=1, k=2
    # DCG = 1/log2(3) = 0.63093; IDCG = 1.0 → 0.63093
    nd2 = ndcg_at_k([False, True], relevant_total=1, k=2)
    expected_nd2 = 1.0 / math.log2(3)
    tests.append({"name": "NDCG@2: relevant second", "expected": round(expected_nd2, 6),
                  "actual": round(nd2, 6), "pass": abs(nd2 - expected_nd2) < 1e-9})
    # NDCG@1 with relevant at rank 2 → 0
    nd3 = ndcg_at_k([False, True], relevant_total=1, k=1)
    tests.append({"name": "NDCG@1: relevant at rank 2 (truncated)", "expected": 0.0,
                  "actual": round(nd3, 6), "pass": abs(nd3 - 0.0) < 1e-9})

    # --- Relevance mapping ---
    passage = "Artificial intelligence enables computer systems to perform tasks."
    chunk_in = "Intro. Artificial intelligence enables computer systems to perform tasks. Outro."
    chunk_out = "Something entirely different about databases."
    tests.append({"name": "Relevance: passage inside chunk",
                  "expected": True, "actual": chunk_is_relevant(chunk_in, [passage]),
                  "pass": chunk_is_relevant(chunk_in, [passage]) is True})
    tests.append({"name": "Relevance: passage not in chunk",
                  "expected": False, "actual": chunk_is_relevant(chunk_out, [passage]),
                  "pass": chunk_is_relevant(chunk_out, [passage]) is False})

    # Split passage: half in each chunk (n-gram fallback)
    long_passage = (
        "Data engineering focuses on collecting, transforming, storing, "
        "and delivering reliable data for analytics systems."
    )
    half1 = "Data engineering focuses on collecting, transforming, storing,"
    half2 = "and delivering reliable data for analytics systems."
    cov1 = passage_coverage(long_passage, half1)
    tests.append({"name": "Coverage: half passage ~0.5",
                  "expected": ">= 0.4", "actual": round(cov1, 4),
                  "pass": cov1 >= 0.4})

    return tests


# ---------------------------------------------------------------------------
# Main experiment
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
        raise RuntimeError("Unit validation failed. Aborting experiment.")

    print("\n========== 2. LOAD SOURCE DOCUMENT ==========")
    if not SOURCE_DOCUMENT.exists():
        raise FileNotFoundError(f"Source document not found: {SOURCE_DOCUMENT}")
    raw_text = SOURCE_DOCUMENT.read_text(encoding="utf-8-sig")
    from ai_engine.cleaning.text_cleaner import TextCleaner
    cleaned_text = TextCleaner.clean(raw_text)
    print(f"Source: {SOURCE_DOCUMENT.name}")
    print(f"Raw chars: {len(raw_text)}, cleaned chars: {len(cleaned_text)}")

    print("\n========== 3. LOAD BENCHMARK ==========")
    from ai_evaluation.benchmark_loader import load_from_jsonl
    cases, load_stats = load_from_jsonl(BENCHMARK_PATH)
    validation = load_stats.get("validation")
    if validation is not None and hasattr(validation, "is_valid") and not validation.is_valid:
        raise RuntimeError("Benchmark validation failed.")
    evaluable_cases = [c for c in cases if c.category != "insufficient_info"]
    excluded_cases = [c for c in cases if c.category == "insufficient_info"]
    print(f"Loaded {len(cases)} cases: {len(evaluable_cases)} evaluable, "
          f"{len(excluded_cases)} excluded (insufficient_info)")

    print("\n========== 4. LOAD EMBEDDING MODEL ==========")
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(EMBEDDING_MODEL)
    print(f"Model: {EMBEDDING_MODEL}")

    # Token counter from the recursive chunker's tokenizer
    from ai_engine.chunking.recursive_chunker import RecursiveChunker
    probe_chunker = RecursiveChunker(chunk_size=200, chunk_overlap=30)
    token_counter = probe_chunker._token_count
    print(f"Token counter ready (MiniLM tokenizer)")

    print("\n========== 5. RUN CONFIGURATIONS ==========")
    from ai_engine.chunking.recursive_chunker import RecursiveChunker as RC

    config_results = []

    for cfg in CONFIGS:
        size, overlap = cfg["chunk_size"], cfg["chunk_overlap"]
        config_key = f"size_{size}_overlap_{overlap}"
        print(f"\n--- {config_key} ---")

        start = time.time()
        chunker = RC(chunk_size=size, chunk_overlap=overlap)
        chunks = chunker.split_text(cleaned_text)
        chunk_time = time.time() - start

        if not chunks:
            print("  WARNING: 0 chunks produced, skipping.")
            config_results.append({
                "config_key": config_key, "chunk_size": size,
                "chunk_overlap": overlap, "error": "no chunks produced",
            })
            continue

        stats = compute_chunk_statistics(chunks, token_counter)
        print(f"  Chunks: {stats['num_chunks']}, "
              f"tokens avg={stats['avg_tokens']} min={stats['min_tokens']} "
              f"max={stats['max_tokens']} total={stats['total_tokens']}")

        # Embed chunks (in-memory, no Qdrant)
        chunk_embeddings = model.encode(chunks, normalize_embeddings=True)

        # Per-case retrieval evaluation
        per_case = []
        for case in evaluable_cases:
            case_id = case.case_id
            question = case.question
            passages = case.relevant_passages

            # Ground-truth relevance per chunk (passage-based)
            relevance_flags_per_chunk = [
                chunk_is_relevant(c, passages) for c in chunks
            ]
            relevant_total = sum(relevance_flags_per_chunk)

            # Query embedding + cosine similarity ranking
            query_emb = model.encode([question], normalize_embeddings=True)[0]
            scores = chunk_embeddings @ query_emb  # cosine (normalized)
            ranked_indices = sorted(range(len(chunks)), key=lambda i: -scores[i])

            # Ranked relevance flags
            ranked_flags = [relevance_flags_per_chunk[i] for i in ranked_indices]

            entry = {
                "case_id": case_id,
                "relevant_total": relevant_total,
                "metrics": {},
            }
            if relevant_total == 0:
                # No chunk contains a relevant passage (unexpected for this corpus)
                for k in K_VALUES:
                    entry["metrics"][f"precision_at_{k}"] = 0.0
                    entry["metrics"][f"recall_at_{k}"] = 0.0
                    entry["metrics"][f"ndcg_at_{k}"] = 1.0
                entry["metrics"]["reciprocal_rank"] = 0.0
            else:
                for k in K_VALUES:
                    entry["metrics"][f"precision_at_{k}"] = round(
                        precision_at_k(ranked_flags, k), 4)
                    entry["metrics"][f"recall_at_{k}"] = round(
                        recall_at_k(ranked_flags, relevant_total, k), 4)
                    entry["metrics"][f"ndcg_at_{k}"] = round(
                        ndcg_at_k(ranked_flags, relevant_total, k), 4)
                entry["metrics"]["reciprocal_rank"] = round(
                    reciprocal_rank(ranked_flags), 4)

            per_case.append(entry)

        # Macro averages
        macro: Dict[str, float] = {}
        for k in K_VALUES:
            for prefix in ("precision_at", "recall_at", "ndcg_at"):
                key = f"{prefix}_{k}"
                vals = [e["metrics"][key] for e in per_case]
                macro[key] = round(statistics.mean(vals), 4) if vals else None
        rr_vals = [e["metrics"]["reciprocal_rank"] for e in per_case]
        macro["mrr"] = round(statistics.mean(rr_vals), 4) if rr_vals else None

        elapsed = time.time() - start
        print(f"  Macro: P@1={macro['precision_at_1']} R@1={macro['recall_at_1']} "
              f"MRR={macro['mrr']} NDCG@10={macro['ndcg_at_10']} "
              f"({elapsed:.2f}s)")

        config_results.append({
            "config_key": config_key,
            "chunk_size": size,
            "chunk_overlap": overlap,
            "chunk_statistics": stats,
            "macro_averages": macro,
            "per_case": per_case,
            "execution_time_seconds": round(elapsed, 4),
        })

    print("\n========== 6. SELECT BEST CONFIG ==========")
    valid_results = [r for r in config_results if "macro_averages" in r]
    if not valid_results:
        raise RuntimeError("No valid configuration results.")

    # Primary: NDCG@10, tiebreak: MRR
    best = max(
        valid_results,
        key=lambda r: (
            r["macro_averages"].get("ndcg_at_10") or 0,
            r["macro_averages"].get("mrr") or 0,
        ),
    )
    print(f"Best config: {best['config_key']} "
          f"(NDCG@10={best['macro_averages']['ndcg_at_10']}, "
          f"MRR={best['macro_averages']['mrr']})")

    # Ranking table
    print("\n  Ranking (by NDCG@10, then MRR):")
    ranked = sorted(
        valid_results,
        key=lambda r: (
            r["macro_averages"].get("ndcg_at_10") or 0,
            r["macro_averages"].get("mrr") or 0,
        ),
        reverse=True,
    )
    for i, r in enumerate(ranked, 1):
        m = r["macro_averages"]
        print(f"    {i}. {r['config_key']}: NDCG@10={m['ndcg_at_10']}, "
              f"MRR={m['mrr']}, chunks={r['chunk_statistics']['num_chunks']}")

    print("\n========== 7. SAVE REPORTS ==========")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = OUTPUT_DIR / f"chunking_{timestamp}.json"
    csv_path = OUTPUT_DIR / f"chunking_{timestamp}.csv"

    report = {
        "evaluation": "Chunking Experiments",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source_document": str(SOURCE_DOCUMENT),
        "benchmark_path": str(BENCHMARK_PATH),
        "embedding_model": EMBEDDING_MODEL,
        "relevance_mapping": (
            "passage-based (relevant_passages substring + "
            f"char-{CHAR_NGRAM_SIZE}-gram fallback >= {PASSAGE_COVERAGE_THRESHOLD})"
        ),
        "offline_evaluation": True,
        "database_writes": False,
        "unit_validation": {"all_passed": all_passed, "tests": tests},
        "statistics": {
            "total_cases": len(cases),
            "evaluable_cases": len(evaluable_cases),
            "excluded_insufficient_info": len(excluded_cases),
        },
        "configurations": config_results,
        "best_config": {
            "config_key": best["config_key"],
            "chunk_size": best["chunk_size"],
            "chunk_overlap": best["chunk_overlap"],
            "selection_metric": "ndcg_at_10 (tiebreak: mrr)",
            "ndcg_at_10": best["macro_averages"]["ndcg_at_10"],
            "mrr": best["macro_averages"]["mrr"],
        },
    }

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    # CSV: one row per configuration
    csv_fields = [
        "config_key", "chunk_size", "chunk_overlap", "num_chunks",
        "avg_tokens", "min_tokens", "max_tokens", "total_tokens",
        "precision_at_1", "recall_at_1", "ndcg_at_1",
        "precision_at_3", "recall_at_3", "ndcg_at_3",
        "precision_at_5", "recall_at_5", "ndcg_at_5",
        "precision_at_10", "recall_at_10", "ndcg_at_10",
        "mrr", "execution_time_seconds",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for r in config_results:
            if "macro_averages" not in r:
                continue
            s = r["chunk_statistics"]
            m = r["macro_averages"]
            row = {
                "config_key": r["config_key"],
                "chunk_size": r["chunk_size"],
                "chunk_overlap": r["chunk_overlap"],
                "num_chunks": s["num_chunks"],
                "avg_tokens": s["avg_tokens"],
                "min_tokens": s["min_tokens"],
                "max_tokens": s["max_tokens"],
                "total_tokens": s["total_tokens"],
                "mrr": m["mrr"],
                "execution_time_seconds": r["execution_time_seconds"],
            }
            for k in K_VALUES:
                row[f"precision_at_{k}"] = m[f"precision_at_{k}"]
                row[f"recall_at_{k}"] = m[f"recall_at_{k}"]
                row[f"ndcg_at_{k}"] = m[f"ndcg_at_{k}"]
            writer.writerow(row)

    print(f"  JSON report: {json_path}")
    print(f"  CSV report:  {csv_path}")
    print("\nEXPERIMENT COMPLETED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
