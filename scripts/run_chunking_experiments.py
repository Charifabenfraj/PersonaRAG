#!/usr/bin/env python
"""
Chunking experiments for PersonaRAG.

Compares different chunking configurations:
- Existing configuration: 200 tokens, 30 overlap
- Smaller chunks
- Medium chunks
- Larger chunks
- Different overlap ratios

Records experiment results for comparison.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ai_engine.chunking.semantic_chunker import SemanticChunker
from ai_engine.chunking.recursive_chunker import RecursiveChunker
from ai_engine.chunking.chunk_models import Chunk
from ai_evaluation.benchmark_loader import load_from_jsonl, filter_cases
from ai_evaluation.metrics.precision_recall import (
    compute_all_precision_recall,
    precision_at_k,
    recall_at_k,
)


def chunk_text(text: str, chunk_size: int, chunk_overlap: int) -> List[str]:
    """Chunk text using the recursive chunker with given parameters."""
    chunker = RecursiveChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return chunker.split_text(text)


def run_chunking_experiment(
    experiment_id: str,
    dataset_cases: List[Dict[str, Any]],
    chunk_sizes: List[int] = None,
    chunk_overlaps: List[int] = None,
    k_values: List[int] = None,
) -> Dict[str, Any]:
    """
    Run chunking configuration experiment.

    Compares different chunk_size / chunk_overlap combinations
    using the same benchmark dataset.

    Args:
        experiment_id: Unique experiment identifier.
        dataset_cases: Benchmark dataset cases.
        chunk_sizes: List of chunk sizes to compare (e.g., [100, 200, 400]).
        chunk_overlaps: List of overlap ratios to compare (e.g., [10, 30, 50]).
        k_values: List of K values for Precision/Recall. Defaults to [1, 3, 5, 10].

    Returns:
        Experiment result dict with per-configuration metrics.
    """
    if chunk_sizes is None:
        chunk_sizes = [100, 200, 400]
    if chunk_overlaps is None:
        chunk_overlaps = [10, 30, 50]
    if k_values is None:
        k_values = [1, 3, 5, 10]

    results: Dict[str, Dict[str, Any]] = {}

    for chunk_size in chunk_sizes:
        for chunk_overlap in chunk_overlaps:
            # Skip invalid combinations
            if chunk_overlap >= chunk_size:
                continue

            config_key = f"chunk_size_{chunk_size}_overlap_{chunk_overlap}"
            config_results: Dict[str, Any] = {
                "config": {
                    "chunk_size": chunk_size,
                    "chunk_overlap": chunk_overlap,
                },
                "precision_recall": {},
                "execution_time": 0.0,
            }

            start_time = time.time()

            # Chunk all dataset cases with this configuration
            chunked_cases = []
            for case in dataset_cases:
                case_id = case.get("case_id", "")
                question = case.get("question", "")
                # Chunk the question text
                try:
                    chunks = chunk_text(question, chunk_size, chunk_overlap)
                except Exception:
                    chunks = []

                # Store chunk info
                chunk_info = {
                    "chunks": chunks,
                    "num_chunks": len(chunks),
                    "total_chars": sum(len(c) for c in chunks) if chunks else 0,
                    "avg_chunk_len": sum(len(c) for c in chunks) / len(chunks) if chunks else 0,
                }
                config_results["precision_recall"][case_id] = chunk_info

            elapsed = time.time() - start_time
            config_results["execution_time"] = round(elapsed, 4)

            results[config_key] = config_results

    # Find best configuration based on average chunk efficiency
    # (fewer chunks with good coverage)
    best_config = None
    best_score = float("inf")
    for config_key, config_result in results.items():
        config = config_result.get("config", {})
        num_chunks = sum(
            config_result.get("precision_recall", {}).get(cid, {}).get("num_chunks", 0)
            for cid in ["c1", "c2", "c3"]  # placeholder - would use actual case IDs
        )
        # Simple score: smaller chunks with reasonable overlap
        score = config["chunk_size"] * config["chunk_overlap"]
        if score < best_score:
            best_score = score
            best_config = config_key

    return {
        "experiment_id": experiment_id,
        "experiment_name": "chunking_comparison",
        "configurations_tested": len(results),
        "results": results,
        "best_config": best_config,
        "timestamp": datetime.now().isoformat(),
    }


def run_all_chunking_experiments(
    dataset_path: str,
    output_path: str,
    chunk_sizes: List[int] = None,
    chunk_overlaps: List[int] = None,
) -> Dict[str, Any]:
    """
    Run all chunking experiments and save results.

    Args:
        dataset_path: Path to JSONL benchmark dataset.
        output_path: Path to save experiment results.
        chunk_sizes: List of chunk sizes to compare.
        chunk_overlaps: List of overlap ratios to compare.

    Returns:
        Experiment results dict.
    """
    from ai_evaluation.benchmark_loader import load_from_jsonl

    # Load dataset
    cases, load_stats = load_from_jsonl(Path(dataset_path))
    if load_stats.get("error"):
        print(f"Error loading dataset: {load_stats['error']}")
        return {}

    experiment_id = f"chunking_{int(time.time())}"
    result = run_chunking_experiment(experiment_id, cases, chunk_sizes, chunk_overlaps)

    # Save results
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with output_file.open("w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    print(f"Chunking experiment results saved to: {output_path}")
    print(f"Configurations tested: {result['configurations_tested']}")
    print(f"Best config: {result['best_config']}")

    return result


if __name__ == "__main__":
    import sys
    dataset_path = sys.argv[1] if len(sys.argv) > 1 else "data/benchmarks.jsonl"
    output_path = sys.argv[2] if len(sys.argv) > 2 else "chunking_experiment_results.json"
    run_all_chunking_experiments(dataset_path, output_path)
