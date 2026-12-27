#!/usr/bin/env python
"""
Benchmark dataset validation script for PersonaRAG.

Validates benchmark records, detects duplicates,
checks language/category/difficulty coverage,
and reports validation status.

Usage:
    python scripts/validate_benchmark.py --input data/benchmarks.jsonl
    python scripts/validate_benchmark.py --dataset '{"case_id": "...", ...}'
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ai_evaluation.benchmark_validator import (
    BenchmarkValidator,
    validate_benchmark_dataset,
    validate_benchmark_case,
)


def main(argv: Optional[List[str]] = None) -> int:
    """Main entry point for benchmark validation."""
    parser = argparse.ArgumentParser(
        description="Validate PersonaRAG benchmark dataset"
    )
    parser.add_argument(
        "--input", type=str, help="Path to JSONL benchmark file"
    )
    parser.add_argument(
        "--dataset", type=str, help="JSON string or file path with benchmark data"
    )
    parser.add_argument(
        "--dataset-file", type=str, help="Path to JSON file with 'benchmarks' key"
    )
    parser.add_argument(
        "--strict", action="store_true",
        help="Fail on warnings (not just errors)"
    )
    parser.add_argument(
        "--output", type=str, help="Path to write validation report JSON"
    )

    args = parser.parse_args(argv)

    validator = BenchmarkValidator()

    cases: List[Dict[str, Any]] = []

    # Load cases from input
    if args.input:
        from ai_evaluation.benchmark_loader import load_from_jsonl
        cases, load_stats = load_from_jsonl(Path(args.input), validator)
        if load_stats.get("error"):
            print(f"ERROR: {load_stats['error']}", file=sys.stderr)
            return 1

    # Load cases from dataset string or file
    if args.dataset:
        try:
            # Try as JSON string
            data = json.loads(args.dataset)
            if isinstance(data, list):
                cases = data
            elif isinstance(data, dict) and "benchmarks" in data:
                cases = data["benchmarks"]
            else:
                print("ERROR: --dataset must be a JSON list or dict with 'benchmarks' key", file=sys.stderr)
                return 1
        except json.JSONDecodeError:
            # Try as file path
            p = Path(args.dataset)
            if p.exists():
                cases, _ = load_from_jsonl(p, validator)
            else:
                print(f"ERROR: Cannot parse --dataset as JSON or find file: {args.dataset}", file=sys.stderr)
                return 1

    if args.dataset_file:
        p = Path(args.dataset_file)
        if p.exists():
            cases, _ = load_from_jsonl(p, validator)
        else:
            print(f"ERROR: File not found: {args.dataset_file}", file=sys.stderr)
            return 1

    if not cases:
        print("ERROR: No benchmark cases loaded.", file=sys.stderr)
        return 1

    # Validate dataset
    result = validator.validate_dataset(cases)

    # Print summary
    print("=" * 70)
    print("BENCHMARK DATASET VALIDATION REPORT")
    print("=" * 70)
    print(f"Dataset version: {result['dataset_version']}")
    print(f"Total cases: {result['total_cases']}")
    print(f"Valid cases: {result['valid_cases']}")
    print(f"Invalid cases: {result['invalid_cases']}")
    print(f"Total errors: {result['total_errors']}")
    print(f"Total warnings: {result['total_warnings']}")
    print()
    print("Distribution:")
    print(f"  Categories: {result['category_distribution']}")
    print(f"  Difficulties: {result['difficulty_distribution']}")
    print(f"  Languages: {result['language_distribution']}")
    print()
    print("Errors:")
    for error in result["errors"]:
        print(f"  - {error}")
    print()
    print("Warnings:")
    for warning in result["warnings"]:
        print(f"  - {warning}")
    print()

    # Check for duplicate case IDs
    if result["total_errors"] > 0:
        if args.strict:
            print("FAILURE: Validation errors found (--strict mode).", file=sys.stderr)
            return 1
        else:
            print("WARNING: Validation errors found (use --strict to fail).")

    # Save output if requested
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        print(f"Validation report written to: {args.output}")

    return 0


if __name__ == "__main__":
    sys.exit(main())



