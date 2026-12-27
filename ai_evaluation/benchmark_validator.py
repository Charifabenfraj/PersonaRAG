"""
Benchmark dataset validator for PersonaRAG.

Validates benchmark records for required fields,
detects duplicates, checks language/category/difficulty,
and ensures ground-truth annotations are present.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set


@dataclass
class ValidationError:
    """Represents a validation error found in a benchmark case."""
    field: str
    message: str
    severity: str = "error"  # "error" | "warning"

    def __str__(self) -> str:
        return f"[{self.severity}] {self.field}: {self.message}"


@dataclass
class ValidationResult:
    """Result of benchmark validation."""
    is_valid: bool
    errors: List[ValidationError]
    warnings: List[ValidationError]
    normalized_case: Dict[str, Any]

    def add_error(self, field: str, message: str, severity: str = "error") -> None:
        """Add a validation error. Marks result as invalid."""
        self.errors.append(ValidationError(field=field, message=message, severity=severity))
        self.is_valid = False

    def add_warning(self, field: str, message: str) -> None:
        """Add a validation warning."""
        self.warnings.append(ValidationError(field=field, message=message, severity="warning"))


def _normalize_ids(ids: Any) -> List[str]:
    """Normalize a list of IDs to a sorted list of strings."""
    if isinstance(ids, str):
        return [ids.strip()]
    if isinstance(ids, list):
        return sorted([str(i).strip() for i in ids if i is not None])
    return []


def _normalize_metadata(metadata: Any) -> Dict[str, Any]:
    """Normalize metadata dict, ensuring string values."""
    if isinstance(metadata, dict):
        return {str(k).strip(): str(v).strip() for k, v in metadata.items()}
    return {}

normalize_metadata = _normalize_metadata


class BenchmarkValidator:
    """
    Validates benchmark dataset records.

    Supports:
    - Required field validation
    - Duplicate case ID detection
    - Language/category/difficulty coverage checks
    - Ground-truth annotation validation
    - Dataset versioning
    - Normalization for consistent comparison
    """

    # Required fields for each benchmark case
    REQUIRED_FIELDS = {
        "case_id",
        "tenant_id",
        "question",
        "expected_answer",
        "relevant_document_ids",
        "relevant_chunk_ids",
        "relevant_passages",
        "expected_sources",
        "difficulty",
        "category",
        "language",
        "metadata",
    }

    # Valid values for categorical fields
    VALID_DIFFICULTIES = {"easy", "medium", "hard"}
    VALID_CATEGORIES = {
        "direct_factual",
        "multi_document",
        "synthesis",
        "insufficient_info",
        "ambiguous",
    }
    VALID_LANGUAGES = {"en", "fr", "ar", "de", "es", "zh", "ru"}

    def __init__(self, dataset_version: str = "1.0.0"):
        self.dataset_version = dataset_version
        self.seen_case_ids: Set[str] = set()

    def normalize_case(self, case: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize a benchmark case for consistent validation and comparison."""
        normalized = {
            "case_id": case.get("case_id", "").strip(),
            "tenant_id": case.get("tenant_id", "").strip(),
            "question": case.get("question", "").strip(),
            "expected_answer": case.get("expected_answer", "").strip(),
            "relevant_document_ids": _normalize_ids(case.get("relevant_document_ids", [])),
            "relevant_chunk_ids": _normalize_ids(case.get("relevant_chunk_ids", [])),
            "relevant_passages": case.get("relevant_passages", []),
            "expected_sources": case.get("expected_sources", []),
            "difficulty": case.get("difficulty", "").strip().lower(),
            "category": case.get("category", "").strip().lower(),
            "language": case.get("language", "").strip().lower(),
            "metadata": _normalize_metadata(case.get("metadata", {})),
            "dataset_version": self.dataset_version,
            # Derived hash for duplicate detection
            "_case_hash": self._compute_case_hash(case),
        }
        return normalized

    def _compute_case_hash(self, case: Dict[str, Any]) -> str:
        """Compute a hash for duplicate detection, based on key content."""
        key_fields = ["question", "expected_answer", "relevant_chunk_ids", "difficulty", "category", "language"]
        key_values = "||".join(str(case.get(f, "")) for f in key_fields)
        return hashlib.sha256(key_values.encode("utf-8")).hexdigest()[:16]

    def validate_case(self, case: Dict[str, Any]) -> ValidationResult:
        """
        Validate a single benchmark case.

        Returns a ValidationResult with is_valid, errors,
        warnings, and the normalized case dict.
        """
        result = ValidationResult(
            is_valid=True,
            errors=[],
            warnings=[],
            normalized_case={},
        )

        # Normalize the case
        normalized = self.normalize_case(case)
        result.normalized_case = normalized

        # Check required fields
        for field in self.REQUIRED_FIELDS:
            value = normalized.get(field, "")
            # Treat empty dicts and empty lists as present (not missing),
            # but flag None, empty strings, and other falsy values
            if (value is None or value == "") and not isinstance(value, (dict, list)):
                result.add_error(field, f"Required field is empty or missing")

        # Validate difficulty
        difficulty = normalized.get("difficulty", "")
        if difficulty and difficulty not in self.VALID_DIFFICULTIES:
            result.add_error(
                "difficulty",
                f"Invalid difficulty '{difficulty}'. Must be one of {self.VALID_DIFFICULTIES}",
            )

        # Validate category
        category = normalized.get("category", "")
        if category and category not in self.VALID_CATEGORIES:
            result.add_error(
                "category",
                f"Invalid category '{category}'. Must be one of {self.VALID_CATEGORIES}",
            )

        # Validate language
        language = normalized.get("language", "")
        if language and language not in self.VALID_LANGUAGES:
            result.add_error(
                "language",
                f"Invalid language '{language}'. Must be one of {self.VALID_LANGUAGES}",
            )

        # Check for duplicate case IDs
        case_id = normalized.get("case_id", "")
        if case_id in self.seen_case_ids:
            result.add_error(
                "case_id",
                f"Duplicate case ID detected: {case_id}",
                severity="error",
            )
        else:
            self.seen_case_ids.add(case_id)

        # Validate ground-truth annotations are present
        if not normalized.get("relevant_document_ids"):
            result.add_warning(
                "relevant_document_ids",
                "No relevant document IDs provided - evaluation may be limited",
            )

        if not normalized.get("relevant_chunk_ids"):
            result.add_warning(
                "relevant_chunk_ids",
                "No relevant chunk IDs provided - evaluation may be limited",
            )

        # Validate metadata has useful information
        metadata = normalized.get("metadata", {})
        if not metadata:
            result.add_warning("metadata", "No metadata provided - consider adding tenant/context info")

        return result

    def validate_dataset(self, cases: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validate an entire benchmark dataset.

        Returns a summary dict with validation statistics.
        """
        all_errors: List[ValidationError] = []
        all_warnings: List[ValidationError] = []
        valid_count = 0
        invalid_count = 0
        category_counts: Dict[str, int] = {}
        difficulty_counts: Dict[str, int] = {}
        language_counts: Dict[str, int] = {}

        for case in cases:
            result = self.validate_case(case)
            if result.is_valid:
                valid_count += 1
            else:
                invalid_count += 1
                all_errors.extend(result.errors)
                all_warnings.extend(result.warnings)

            # Count categories/difficulties/languages from valid cases
            if result.normalized_case:
                cat = result.normalized_case.get("category", "unknown")
                diff = result.normalized_case.get("difficulty", "unknown")
                lang = result.normalized_case.get("language", "unknown")
                category_counts[cat] = category_counts.get(cat, 0) + 1
                difficulty_counts[diff] = difficulty_counts.get(diff, 0) + 1
                language_counts[lang] = language_counts.get(lang, 0) + 1

        return {
            "dataset_version": self.dataset_version,
            "total_cases": len(cases),
            "valid_cases": valid_count,
            "invalid_cases": invalid_count,
            "total_errors": len(all_errors),
            "total_warnings": len(all_warnings),
            "errors": [str(e) for e in all_errors],
            "warnings": [str(e) for e in all_warnings],
            "category_distribution": category_counts,
            "difficulty_distribution": difficulty_counts,
            "language_distribution": language_counts,
            "seen_case_ids": list(self.seen_case_ids),
        }


def validate_benchmark_case(case: Dict[str, Any], dataset_version: str = "1.0.0") -> ValidationResult:
    """Quick validation of a single benchmark case."""
    validator = BenchmarkValidator(dataset_version=dataset_version)
    return validator.validate_case(case)


def validate_benchmark_dataset(cases: List[Dict[str, Any]], dataset_version: str = "1.0.0") -> Dict[str, Any]:
    """Quick validation of an entire benchmark dataset."""
    validator = BenchmarkValidator(dataset_version=dataset_version)
    return validator.validate_dataset(cases)
