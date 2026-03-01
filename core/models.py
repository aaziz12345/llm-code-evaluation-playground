"""Shared data models for repository evaluation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class RepoContext:
    """Context object shared across the evaluation pipeline."""

    repo_url: str
    repo_name: str
    local_path: Path
    language: str
    has_tests: bool
    test_framework: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class TestRunResult:
    """Normalized test execution result."""

    command: str
    exit_code: int
    tests_total: int
    tests_failed: int
    tests_passed: int
    execution_time_seconds: float
    stdout: str = ""
    stderr: str = ""
    timeout: bool = False


@dataclass(slots=True)
class CoverageResult:
    """Normalized code coverage result."""

    line_coverage_pct: float | None
    branch_coverage_pct: float | None
    tool: str | None
    available: bool
    details: str = ""


@dataclass(slots=True)
class StaticMetrics:
    """Simple static repository metrics."""

    file_count: int
    loc: int
    large_files: list[str]
    has_readme: bool


@dataclass(slots=True)
class EvaluationReport:
    """Persisted output report for a repository run."""

    repo_url: str
    repo_name: str
    evaluated_at_utc: datetime
    language: str
    tests: dict[str, Any]
    coverage: dict[str, Any]
    static_metrics: dict[str, Any]
    score: float
    summary: str
