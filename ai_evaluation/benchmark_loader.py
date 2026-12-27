"""
Benchmark dataset loader for PersonaRAG.

Loads benchmark cases from JSON/JSONL files, performs validation,
provides case selection by various criteria, and supports
versioned benchmark datasets.

Supports:
- Loading from JSON/JSONL files
- Case filtering by tenant, language, category, difficulty
- Duplicate detection and reporting
- Dataset versioning
- Integration with BenchmarkValidator
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from ai_evaluation.benchmark_validator import (
    BenchmarkValidator,
    ValidationResult,
    normalize_metadata,
)


def _detect_duplicate_ids(cases: List["BenchmarkCase"]) -> List[str]:
    """Detect duplicate case IDs in a list."""
    seen: Set[str] = set()
    duplicates: List[str] = []
    for case in cases:
        if case.case_id in seen:
            duplicates.append(case.case_id)
        else:
            seen.add(case.case_id)
    return duplicates


def load_from_jsonl(filepath: Path, validator: Optional[BenchmarkValidator] = None) -> tuple:
    """
    Load benchmark cases from a JSONL file.

    Each line should be a valid JSON object representing a benchmark case.
    Returns (cases_list, load_stats) where load_stats includes
    records_loaded, records_skipped, duplicates_found.
    """
    cases: List["BenchmarkCase"] = []
    records_loaded = 0
    records_skipped = 0
    duplicates_found = 0
    skipped_lines: List[int] = []

    if not filepath.exists():
        return cases, {
            "records_loaded": 0,
            "records_skipped": 0,
            "duplicates_found": 0,
            "error": f"File not found: {filepath}",
            "total_lines": 0,
        }

    try:
        with filepath.open("r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue

                try:
                    data = json.loads(line)
                except json.JSONDecodeError as e:
                    records_skipped += 1
                    skipped_lines.append(line_num)
                    continue

                # Create BenchmarkCase from dict
                try:
                    case = BenchmarkCase(
                        case_id=data.get("case_id", f"case_{line_num}"),
                        tenant_id=data.get("tenant_id", ""),
                        question=data.get("question", ""),
                        expected_answer=data.get("expected_answer", ""),
                        relevant_document_ids=data.get("relevant_document_ids", []),
                        relevant_chunk_ids=data.get("relevant_chunk_ids", []),
                        relevant_passages=data.get("relevant_passages", []),
                        expected_sources=data.get("expected_sources", []),
                        difficulty=data.get("difficulty", "medium"),
                        category=data.get("category", "direct_factual"),
                        language=data.get("language", "en"),
                        metadata=data.get("metadata", {}),
                        source=data.get("source", "unknown"),
                        verified=data.get("verified", False),
                    )
                except (ValueError, KeyError) as e:
                    records_skipped += 1
                    skipped_lines.append(line_num)
                    continue

                # Check for duplicates
                if any(c.case_id == case.case_id for c in cases):
                    duplicates_found += 1
                    continue

                cases.append(case)
                records_loaded += 1

    except Exception as e:
        # If there's a major error reading the file, record it
        load_stats["error"] = f"Error reading file {filepath}: {e}"

    # Run validation if validator provided
    validation_result: ValidationResult
    if validator:
        case_dicts = [c.to_dict() for c in cases]
        validation_result = validator.validate_dataset(case_dicts)
    else:
        validation_result = ValidationResult(
            is_valid=True, errors=[], warnings=[], normalized_case={}
        )

    load_stats = {
        "records_loaded": records_loaded,
        "records_skipped": records_skipped,
        "duplicates_found": duplicates_found,
        "total_lines": records_loaded + records_skipped,
        "skipped_lines": skipped_lines,
        "error": None,
    }

    return cases, {**load_stats, "validation": validation_result}


def load_from_json(filepath: Path, validator: Optional[BenchmarkValidator] = None) -> tuple:
    """
    Load benchmark cases from a JSON file.

    Expected format: {"benchmarks": [...]} or a list of benchmark dicts directly.
    Returns (cases_list, load_stats) same interface as load_from_jsonl.
    """
    cases: List["BenchmarkCase"] = []
    load_stats = {"records_loaded": 0, "records_skipped": 0, "duplicates_found": 0, "error": None}

    if not filepath.exists():
        load_stats["error"] = f"File not found: {filepath}"
        return cases, load_stats

    try:
        with filepath.open("r", encoding="utf-8") as f:
            data = json.load(f)

        # Handle both {"benchmarks": [...]} and [...] formats
        benchmark_list = data.get("benchmarks", data) if isinstance(data, dict) else data

        for i, case_data in enumerate(benchmark_list):
            try:
                case = BenchmarkCase(
                    case_id=case_data.get("case_id", f"case_{i}"),
                    tenant_id=case_data.get("tenant_id", ""),
                    question=case_data.get("question", ""),
                    expected_answer=case_data.get("expected_answer", ""),
                    relevant_document_ids=case_data.get("relevant_document_ids", []),
                    relevant_chunk_ids=case_data.get("relevant_chunk_ids", []),
                    relevant_passages=case_data.get("relevant_passages", []),
                    expected_sources=case_data.get("expected_sources", []),
                    difficulty=case_data.get("difficulty", "medium"),
                    category=case_data.get("category", "direct_factual"),
                    language=case_data.get("language", "en"),
                    metadata=case_data.get("metadata", {}),
                    source=case_data.get("source", "unknown"),
                    verified=case_data.get("verified", False),
                )

                # Check for duplicates
                if any(c.case_id == case.case_id for c in cases):
                    load_stats["duplicates_found"] += 1
                    continue

                cases.append(case)
                load_stats["records_loaded"] += 1

            except (ValueError, KeyError) as e:
                load_stats["records_skipped"] += 1
                continue

        load_stats["total_lines"] = load_stats["records_loaded"] + load_stats["records_skipped"]

        # Run validation if validator provided
        if validator:
            case_dicts = [c.to_dict() for c in cases]
            validation_result = validator.validate_dataset(case_dicts)
            load_stats["validation"] = validation_result

    except Exception as e:
        load_stats["error"] = str(e)

    return cases, load_stats


def filter_cases(
    cases: List["BenchmarkCase"],
    *,
    tenant_id: Optional[str] = None,
    language: Optional[str] = None,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    verified_only: bool = False,
) -> List["BenchmarkCase"]:
    """Filter benchmark cases by various criteria."""
    result: List["BenchmarkCase"] = []
    for case in cases:
        if verified_only and not case.verified:
            continue
        if tenant_id and case.tenant_id != tenant_id:
            continue
        if language and case.language != language:
            continue
        if category and case.category != category:
            continue
        if difficulty and case.difficulty != difficulty:
            continue
        result.append(case)
    return result


def select_balanced_dataset(
    cases: List["BenchmarkCase"],
    min_per_category: int = 3,
    min_per_difficulty: int = 3,
    min_per_language: int = 3,
) -> List["BenchmarkCase"]:
    """
    Select a balanced subset of cases ensuring minimum representation
    per category, difficulty, and language.

    Returns the selected balanced subset.
    """
    from collections import defaultdict

    # Group by (category, difficulty, language)
    groups: Dict[tuple, List["BenchmarkCase"]] = defaultdict(list)
    for case in cases:
        key = (case.category, case.difficulty, case.language)
        groups[key].append(case)

    # Check if we have enough cases per group
    selected: List["BenchmarkCase"] = []
    for key, group in groups.items():
        if len(group) >= min_per_category:
            # Select up to min_per_category per difficulty per language
            selected.extend(group[:min_per_category])

    # If we don't have enough, fall back to taking what we have
    if len(selected) < min_per_category * min_per_difficulty * min_per_language:
        # Add remaining cases from under-represented groups
        for key, group in groups.items():
            if len(selected) >= min_per_category * min_per_difficulty * min_per_language:
                break
            for case in group:
                if case not in selected:
                    selected.append(case)

    return selected


class BenchmarkCase:
    """Represents a single benchmark case with validated fields."""

    def __init__(
        self,
        case_id: str,
        tenant_id: str,
        question: str,
        expected_answer: str,
        relevant_document_ids: List[str],
        relevant_chunk_ids: List[str],
        relevant_passages: List[str],
        expected_sources: List[Dict[str, Any]],
        difficulty: str,
        category: str,
        language: str,
        metadata: Dict[str, Any],
        source: str = "unknown",
        verified: bool = False,
    ):
        self.case_id = case_id
        self.tenant_id = tenant_id
        self.question = question
        self.expected_answer = expected_answer
        self.relevant_document_ids = relevant_document_ids
        self.relevant_chunk_ids = relevant_chunk_ids
        self.relevant_passages = relevant_passages
        self.expected_sources = expected_sources
        self.difficulty = difficulty
        self.category = category
        self.language = language
        self.metadata = metadata
        self.source = source
        self.verified = verified

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict for JSON serialization."""
        return {
            "case_id": self.case_id,
            "tenant_id": self.tenant_id,
            "question": self.question,
            "expected_answer": self.expected_answer,
            "relevant_document_ids": self.relevant_document_ids,
            "relevant_chunk_ids": self.relevant_chunk_ids,
            "relevant_passages": self.relevant_passages,
            "expected_sources": self.expected_sources,
            "difficulty": self.difficulty,
            "category": self.category,
            "language": self.language,
            "metadata": self.metadata,
            "source": self.source,
            "verified": self.verified,
        }

    def __hash__(self) -> int:
        return hash(self.case_id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, BenchmarkCase):
            return NotImplemented
        return self.case_id == other.case_id

    def __repr__(self) -> str:
        return f"<BenchmarkCase case_id={self.case_id} category={self.category} diff={self.difficulty}>"


# Export public interface
__all__ = [
    "BenchmarkCase",
    "load_from_jsonl",
    "load_from_json",
    "filter_cases",
    "select_balanced_dataset",
]
