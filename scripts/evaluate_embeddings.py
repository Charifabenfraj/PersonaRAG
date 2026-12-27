"""
PersonaRAG - Embedding Model Comparison.

Compares embedding models on a fixed chunk corpus:
- sentence-transformers/all-MiniLM-L6-v2   (baseline, production)
- sentence-transformers/all-MiniLM-L12-v2  (deeper MiniLM)
- BAAI/bge-small-en-v1.5                  (popular alternative)

Fixed corpus: source document chunked with RecursiveChunker(100/20)
→ 5 chunks. Chunking is constant across models so only the embedding
variable changes.

Relevance mapping: passage-based (relevant_passages substring +
char-5-gram fallback) — identical to the chunking experiment.

Fully offline: in-memory SentenceTransformer embeddings, cosine
similarity ranking. NO Qdrant/MongoDB writes.

insufficient_info cases are excluded from standard macro averages.
Models that fail to load (e.g. network error) are skipped and recorded.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DOCUMENT = PROJECT_ROOT / "test_data" / "personarag_indexing_test.txt"
BENCHMARK_PATH = PROJECT_ROOT / "data" / "benchmarks.jsonl"
OUTPUT_DIR = PROJECT_ROOT / "reports" / "embedding_comparisons"

K_VALUES = [1, 3, 5, 10]

# Fixed chunking config (isolates the embedding variable)
CHUNK_SIZE = 100
CHUNK_OVERLAP = 20

MODEL_CONFIGS = [
    {"model_name": "sentence-transformers/all-MiniLM-L6-v2", "role": "baseline"},
    {"model_name": "sentence-transformers/all-MiniLM-L12-v2", "role": "candidate"},
    {"model_name": "BAAI/bge-small-en-v1.5", "role": "candidate"},
]

CHAR_NGRAM_SIZE = 5
PASSAGE_COVERAGE_THRESHOLD = 0.4


# ---------------------------------------------------------------------------
# Relevance mapping (identical to evaluate_chunking.py)
# ---------------------------------------------------------------------------

def _normalize_ws(text: str) -> str:
    return " ".join(text.split())


def _char_ngrams(text: str, n: int = CHAR_NGRAM_SIZE) -> set:
    compact = text.replace(" ", "_")
    if len(compact) < n:
        return {compact} if compact else set()
    return {compact[i : i + n] for i in range(len(compact) - n + 1)}


def passage_coverage(passage: str, chunk: str) -> float:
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
    c_norm = _normalize_ws(chunk_text)
    for passage in relevant_passages:
        p_norm = _normalize_ws(passage)
        if not p_norm:
            continue
        if p_norm in c_norm:
            return True
        if passage_coverage(passage, chunk_text) >= threshold:
            return True
    return False


# ---------------------------------------------------------------------------
# Metric helpers (identical to evaluate_chunking.py)
# ---------------------------------------------------------------------------

def precision_at_k(retrieved_flags: List[bool], k: int) -> float:
    if k <= 0:
        return 0.0
    return sum(1 for flag in retrieved_flags[:k] if flag) / k


def recall_at_k(retrieved_flags: List[bool], relevant_total: int, k: int) -> float:
    if k <= 0 or relevant_total == 0:
        return 0.0
    return sum(1 for flag in retrieved_flags[:k] if flag) / relevant_total


def reciprocal_rank(retrieved_flags: List[bool]) -> float:
    for rank, flag in enumerate(retrieved_flags, start=1):
        if flag:
            return 1.0 / rank
    return 0.0


def dcg_at_k(relevance_scores: List[float], k: int) -> float:
    if k <= 0 or not relevance_scores:
        return 0.0
    k = min(k, len(relevance_scores))
    return sum(relevance_scores[i] / math.log2(i + 2) for i in range(k))


def ndcg_at_k(retrieved_flags: List[bool], relevant_total: int, k: int) -> float:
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
# Unit validation
# ---------------------------------------------------------------------------

def validate_with_manual_examples() -> List[Dict[str, Any]]:
    tests = []

    flags = [True, False, True, False]
    p3 = precision_at_k(flags, 3)
    tests.append({"name": "P@3: 2 hits / 3", "expected": round(2 / 3, 6),
                  "actual": round(p3, 6), "pass": abs(p3 - 2 / 3) < 1e-9})
    r1 = recall_at_k(flags, relevant_total=2, k=1)
    tests.append({"name": "R@1: 1 of 2 relevant", "expected": 0.5,
                  "actual": round(r1, 6), "pass": abs(r1 - 0.5) < 1e-9})
    rr = reciprocal_rank([False, True])
    tests.append({"name": "RR: relevant at rank 2", "expected": 0.5,
                  "actual": round(rr, 6), "pass": abs(rr - 0.5) < 1e-9})
    nd = ndcg_at_k([False, True], relevant_total=1, k=2)
    expected = 1.0 / math.log2(3)
    tests.append({"name": "NDCG@2: relevant second", "expected": round(expected, 6),
                  "actual": round(nd, 6), "pass": abs(nd - expected) < 1e-9})

    passage = "Artificial intelligence enables computer systems to perform tasks."
    chunk_in = "Intro. Artificial intelligence enables computer systems to perform tasks. Outro."
    tests.append({"name": "Relevance: passage inside chunk", "expected": True,
                  "actual": chunk_is_relevant(chunk_in, [passage]),
                  "pass": chunk_is_relevant(chunk_in, [passage]) is True})

    return tests


# ---------------------------------------------------------------------------
# Model evaluation
# ---------------------------------------------------------------------------

def evaluate_model(
    model_name: str,
    model,
    chunks: List[str],
    chunk_embeddings,          # np.ndarray (n, dim)
    evaluable_cases: List[Any],
) -> Dict[str, Any]:
    """Run retrieval evaluation for one embedding model."""
    per_case = []
    encode_times = []

    for case in evaluable_cases:
        case_id = case.case_id
        question = case.question
        passages = case.relevant_passages

        relevance_flags = [chunk_is_relevant(c, passages) for c in chunks]
        relevant_total = sum(relevance_flags)

        start = time.time()
        query_emb = model.encode([question], normalize_embeddings=True)[0]
        encode_times.append(time.time() - start)

        scores = chunk_embeddings @ query_emb
        ranked_indices = sorted(range(len(chunks)), key=lambda i: -scores[i])
        ranked_flags = [relevance_flags[i] for i in ranked_indices]

        entry = {"case_id": case_id, "relevant_total": relevant_total, "metrics": {}}
        if relevant_total == 0:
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

    macro: Dict[str, float] = {}
    for k in K_VALUES:
        for prefix in ("precision_at", "recall_at", "ndcg_at"):
            key = f"{prefix}_{k}"
            vals = [e["metrics"][key] for e in per_case]
            macro[key] = round(statistics.mean(vals), 4) if vals else None
    rr_vals = [e["metrics"]["reciprocal_rank"] for e in per_case]
    macro["mrr"] = round(statistics.mean(rr_vals), 4) if rr_vals else None

    return {
        "macro_averages": macro,
        "per_case": per_case,
        "avg_query_encode_ms": round(
            statistics.mean(encode_times) * 1000, 2) if encode_times else None,
    }


# ---------------------------------------------------------------------------
# Main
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
        raise RuntimeError("Unit validation failed. Aborting.")

    print("\n========== 2. LOAD SOURCE DOCUMENT ==========")
    if not SOURCE_DOCUMENT.exists():
        raise FileNotFoundError(f"Source document not found: {SOURCE_DOCUMENT}")
    raw_text = SOURCE_DOCUMENT.read_text(encoding="utf-8-sig")
    from ai_engine.cleaning.text_cleaner import TextCleaner
    cleaned_text = TextCleaner.clean(raw_text)
    print(f"Source: {SOURCE_DOCUMENT.name}, cleaned chars: {len(cleaned_text)}")

    print("\n========== 3. LOAD BENCHMARK ==========")
    from ai_evaluation.benchmark_loader import load_from_jsonl
    cases, load_stats = load_from_jsonl(BENCHMARK_PATH)
    validation = load_stats.get("validation")
    if validation is not None and hasattr(validation, "is_valid") and not validation.is_valid:
        raise RuntimeError("Benchmark validation failed.")
    evaluable_cases = [c for c in cases if c.category != "insufficient_info"]
    excluded_cases = [c for c in cases if c.category == "insufficient_info"]
    print(f"Loaded {len(cases)} cases: {len(evaluable_cases)} evaluable, "
          f"{len(excluded_cases)} excluded")

    print("\n========== 4. BUILD FIXED CORPUS ==========")
    from ai_engine.chunking.recursive_chunker import RecursiveChunker
    chunker = RecursiveChunker(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    chunks = chunker.split_text(cleaned_text)
    token_counter = chunker._token_count
    token_counts = [token_counter(c) for c in chunks]
    print(f"Config: {CHUNK_SIZE}/{CHUNK_OVERLAP} → {len(chunks)} chunks, "
          f"tokens={token_counts}")

    # Precompute relevance per case (independent of model)
    case_relevance: Dict[str, List[bool]] = {}
    for case in evaluable_cases:
        case_relevance[case.case_id] = [
            chunk_is_relevant(c, case.relevant_passages) for c in chunks
        ]

    print("\n========== 5. EVALUATE MODELS ==========")
    from sentence_transformers import SentenceTransformer

    model_results: List[Dict[str, Any]] = []
    skipped_models: List[Dict[str, str]] = []

    for cfg in MODEL_CONFIGS:
        model_name = cfg["model_name"]
        role = cfg["role"]
        print(f"\n--- {model_name} ({role}) ---")

        load_start = time.time()
        try:
            model = SentenceTransformer(model_name)
        except Exception as exc:
            print(f"  SKIPPED: {type(exc).__name__}: {exc}")
            skipped_models.append({
                "model_name": model_name,
                "role": role,
                "error": f"{type(exc).__name__}: {exc}",
            })
            continue
        load_time = time.time() - load_start

        dim = model.get_sentence_embedding_dimension()
        print(f"  Loaded in {load_time:.1f}s, dimension={dim}")

        # Encode corpus
        enc_start = time.time()
        chunk_embeddings = model.encode(chunks, normalize_embeddings=True)
        corpus_encode_time = time.time() - enc_start
        print(f"  Corpus encoded in {corpus_encode_time:.3f}s")

        # Evaluate
        eval_start = time.time()
        result = evaluate_model(model_name, model, chunks, chunk_embeddings,
                                evaluable_cases)
        eval_time = time.time() - eval_start

        m = result["macro_averages"]
        print(f"  Macro: P@1={m['precision_at_1']} R@1={m['recall_at_1']} "
              f"MRR={m['mrr']} NDCG@10={m['ndcg_at_10']}")
        print(f"  Avg query encode: {result['avg_query_encode_ms']} ms, "
              f"total eval {eval_time:.2f}s")

        model_results.append({
            "model_name": model_name,
            "role": role,
            "embedding_dimension": dim,
            "load_time_seconds": round(load_time, 3),
            "corpus_encode_time_seconds": round(corpus_encode_time, 4),
            "macro_averages": m,
            "avg_query_encode_ms": result["avg_query_encode_ms"],
            "per_case": result["per_case"],
        })

        # Free memory before next model
        del model, chunk_embeddings

    if not model_results:
        raise RuntimeError("No models could be evaluated.")

    print("\n========== 6. SELECT BEST MODEL ==========")
    best = max(
        model_results,
        key=lambda r: (
            r["macro_averages"].get("ndcg_at_10") or 0,
            r["macro_averages"].get("mrr") or 0,
        ),
    )
    print(f"Best model: {best['model_name']} "
          f"(NDCG@10={best['macro_averages']['ndcg_at_10']}, "
          f"MRR={best['macro_averages']['mrr']})")

    ranked = sorted(
        model_results,
        key=lambda r: (
            r["macro_averages"].get("ndcg_at_10") or 0,
            r["macro_averages"].get("mrr") or 0,
        ),
        reverse=True,
    )
    print("\n  Ranking (by NDCG@10, then MRR):")
    for i, r in enumerate(ranked, 1):
        m = r["macro_averages"]
        print(f"    {i}. {r['model_name']}: NDCG@10={m['ndcg_at_10']}, "
              f"MRR={m['mrr']}, dim={r['embedding_dimension']}")

    if skipped_models:
        print(f"\n  Skipped models ({len(skipped_models)}):")
        for s in skipped_models:
            print(f"    - {s['model_name']}: {s['error']}")

    print("\n========== 7. SAVE REPORTS ==========")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = OUTPUT_DIR / f"embedding_{timestamp}.json"
    csv_path = OUTPUT_DIR / f"embedding_{timestamp}.csv"

    report = {
        "evaluation": "Embedding Model Comparison",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source_document": str(SOURCE_DOCUMENT),
        "benchmark_path": str(BENCHMARK_PATH),
        "fixed_corpus": {
            "chunking_config": {"chunk_size": CHUNK_SIZE,
                                "chunk_overlap": CHUNK_OVERLAP},
            "num_chunks": len(chunks),
            "token_counts": token_counts,
        },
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
        "models_evaluated": model_results,
        "models_skipped": skipped_models,
        "best_model": {
            "model_name": best["model_name"],
            "role": best["role"],
            "embedding_dimension": best["embedding_dimension"],
            "selection_metric": "ndcg_at_10 (tiebreak: mrr)",
            "ndcg_at_10": best["macro_averages"]["ndcg_at_10"],
            "mrr": best["macro_averages"]["mrr"],
        },
    }

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    # CSV: one row per model
    csv_fields = [
        "model_name", "role", "embedding_dimension",
        "precision_at_1", "recall_at_1", "ndcg_at_1",
        "precision_at_3", "recall_at_3", "ndcg_at_3",
        "precision_at_5", "recall_at_5", "ndcg_at_5",
        "precision_at_10", "recall_at_10", "ndcg_at_10",
        "mrr", "avg_query_encode_ms", "load_time_seconds",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for r in model_results:
            m = r["macro_averages"]
            row = {
                "model_name": r["model_name"],
                "role": r["role"],
                "embedding_dimension": r["embedding_dimension"],
                "mrr": m["mrr"],
                "avg_query_encode_ms": r["avg_query_encode_ms"],
                "load_time_seconds": r["load_time_seconds"],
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
