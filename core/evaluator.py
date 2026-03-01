"""Scoring and reporting layer."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from core.models import CoverageResult, EvaluationReport, RepoContext, StaticMetrics, TestRunResult

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class EvaluationContext:
    """Single context object passed to pluggable metrics."""

    repo: RepoContext
    tests: TestRunResult
    coverage: CoverageResult
    static: StaticMetrics


class EvaluationMetric(ABC):
    """Pluggable score component contract."""

    name: str
    weight: float

    @abstractmethod
    def evaluate(self, repo_context: EvaluationContext) -> float:
        """Return metric score normalized to 0..1."""


class TestsPassedMetric(EvaluationMetric):
    name = "tests_passed_ratio"
    weight = 0.4

    def evaluate(self, repo_context: EvaluationContext) -> float:
        tests = repo_context.tests
        if tests.tests_total <= 0:
            return 0.0
        return min(max(tests.tests_passed / tests.tests_total, 0.0), 1.0)


class CoverageMetric(EvaluationMetric):
    name = "coverage_percentage"
    weight = 0.3

    def evaluate(self, repo_context: EvaluationContext) -> float:
        line_coverage = repo_context.coverage.line_coverage_pct
        if line_coverage is None:
            return 0.0
        return min(max(line_coverage / 100.0, 0.0), 1.0)


class HasTestsMetric(EvaluationMetric):
    name = "has_tests"
    weight = 0.2

    def evaluate(self, repo_context: EvaluationContext) -> float:
        return 1.0 if repo_context.repo.has_tests else 0.0


class ProjectStructureQualityMetric(EvaluationMetric):
    name = "project_structure_quality"
    weight = 0.1

    def evaluate(self, repo_context: EvaluationContext) -> float:
        static = repo_context.static
        score = 0.0
        if static.has_readme:
            score += 0.4
        if static.file_count > 0:
            score += 0.3
        if static.loc > 0:
            score += 0.2
        if len(static.large_files) <= 3:
            score += 0.1
        return min(score, 1.0)


class Evaluator:
    """Aggregate metric scores and persist reports."""

    def __init__(self, output_dir: Path, metrics: list[EvaluationMetric] | None = None) -> None:
        self.output_dir = output_dir
        self.metrics = metrics or [
            TestsPassedMetric(),
            CoverageMetric(),
            HasTestsMetric(),
            ProjectStructureQualityMetric(),
        ]

    def calculate_static_metrics(self, repo_path: Path) -> StaticMetrics:
        file_paths = [
            path
            for path in repo_path.rglob("*")
            if path.is_file() and ".git" not in path.parts and "node_modules" not in path.parts
        ]

        file_count = len(file_paths)
        loc = 0
        large_files: list[str] = []
        for path in file_paths:
            try:
                lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue

            line_count = len(lines)
            loc += line_count
            if line_count >= 800:
                large_files.append(str(path.relative_to(repo_path)))

        has_readme = (repo_path / "README.md").exists() or (repo_path / "readme.md").exists()
        return StaticMetrics(
            file_count=file_count,
            loc=loc,
            large_files=sorted(large_files),
            has_readme=has_readme,
        )

    def build_report(
        self,
        context: RepoContext,
        test_result: TestRunResult,
        coverage: CoverageResult,
        static: StaticMetrics,
    ) -> EvaluationReport:
        eval_context = EvaluationContext(
            repo=context,
            tests=test_result,
            coverage=coverage,
            static=static,
        )

        weighted_total = 0.0
        metric_breakdown: dict[str, float] = {}

        for metric in self.metrics:
            value = metric.evaluate(eval_context)
            metric_breakdown[metric.name] = round(value, 4)
            weighted_total += value * metric.weight

        score = round(weighted_total * 100.0, 2)
        summary = self._summary(context, test_result, coverage, score)

        return EvaluationReport(
            repo_url=context.repo_url,
            repo_name=context.repo_name,
            evaluated_at_utc=datetime.now(timezone.utc),
            language=context.language,
            tests={**asdict(test_result), "metric_breakdown": metric_breakdown},
            coverage=asdict(coverage),
            static_metrics=asdict(static),
            score=score,
            summary=summary,
        )

    def persist_report(self, report: EvaluationReport) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        target = self.output_dir / f"{report.repo_name}.json"
        data = asdict(report)
        data["evaluated_at_utc"] = report.evaluated_at_utc.isoformat()
        target.write_text(json.dumps(data, indent=2), encoding="utf-8")
        logger.info("Report written", extra={"path": str(target)})
        return target

    @staticmethod
    def _summary(
        context: RepoContext,
        test_result: TestRunResult,
        coverage: CoverageResult,
        score: float,
    ) -> str:
        cov_text = (
            f"{coverage.line_coverage_pct:.2f}% line coverage"
            if coverage.line_coverage_pct is not None
            else "coverage unavailable"
        )
        return (
            f"Repository '{context.repo_name}' ({context.language}) scored {score:.2f}/100. "
            f"Tests passed: {test_result.tests_passed}/{test_result.tests_total}; {cov_text}."
        )
