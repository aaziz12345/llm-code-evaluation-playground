"""CLI entrypoint to evaluate a target GitHub repository."""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from pathlib import Path

# Ensure imports work when script is executed directly.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.coverage_calculator import CoverageCalculator
from core.evaluator import Evaluator
from core.logging_utils import configure_logging
from core.models import RepoContext
from core.repo_analyzer import RepoAnalyzer
from core.repo_cloner import RepoCloneError, RepoCloner
from core.test_runner import TestRunner

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate a remote repository with tests and coverage")
    parser.add_argument("repo_url", help="GitHub repository URL")
    parser.add_argument(
        "--output-dir",
        default=str(PROJECT_ROOT / "output" / "reports"),
        help="Directory where JSON reports are written",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=900,
        help="Timeout (seconds) per command",
    )
    parser.add_argument(
        "--write-markdown",
        action="store_true",
        help="Also write a Markdown summary report",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    configure_logging()

    cloner = RepoCloner(timeout_seconds=min(args.timeout_seconds, 180))
    analyzer = RepoAnalyzer()
    test_runner = TestRunner(timeout_seconds=args.timeout_seconds)
    coverage_calculator = CoverageCalculator(timeout_seconds=args.timeout_seconds)
    evaluator = Evaluator(output_dir=Path(args.output_dir))

    repo_path: Path | None = None

    try:
        repo_path = cloner.clone(args.repo_url)
        repo_name = repo_path.name
        metadata = analyzer.analyze(repo_path)

        context = RepoContext(
            repo_url=args.repo_url,
            repo_name=repo_name,
            local_path=repo_path,
            language=metadata["language"],
            has_tests=metadata["has_tests"],
            test_framework=metadata["test_framework"],
            metadata=metadata,
        )

        test_result = test_runner.run(repo_path, context.language)
        coverage = coverage_calculator.calculate(repo_path, context.language)
        static_metrics = evaluator.calculate_static_metrics(repo_path)

        report = evaluator.build_report(context, test_result, coverage, static_metrics)
        report_path = evaluator.persist_report(report)

        _print_console_summary(report_path, report.repo_name)
        if args.write_markdown:
            md_path = _write_markdown_summary(report_path)
            print(f"Markdown summary: {md_path}")

        return 0
    except RepoCloneError as exc:
        logger.error("Clone failed: %s", exc)
        return 2
    except Exception as exc:  # noqa: BLE001
        logger.exception("Evaluation failed: %s", exc)
        return 1
    finally:
        if repo_path is not None:
            temp_root = repo_path.parent
            if temp_root.exists() and temp_root.name.startswith("llm-eval-"):
                shutil.rmtree(temp_root, ignore_errors=True)


def _print_console_summary(report_path: Path, repo_name: str) -> None:
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    print("=" * 72)
    print(f"Evaluation complete: {repo_name}")
    print(f"Language: {payload['language']}")
    print(f"Score: {payload['score']}/100")
    print(
        "Tests: "
        f"{payload['tests']['tests_passed']}/{payload['tests']['tests_total']} passed "
        f"(failed={payload['tests']['tests_failed']})"
    )
    line_cov = payload["coverage"].get("line_coverage_pct")
    print(f"Line coverage: {line_cov if line_cov is not None else 'n/a'}")
    print(f"Report: {report_path}")
    print(payload["summary"])
    print("=" * 72)


def _write_markdown_summary(report_path: Path) -> Path:
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    md_path = report_path.with_suffix(".md")

    content = "\n".join(
        [
            f"# Evaluation Report: {payload['repo_name']}",
            "",
            f"- Repo URL: `{payload['repo_url']}`",
            f"- Evaluated At (UTC): `{payload['evaluated_at_utc']}`",
            f"- Language: `{payload['language']}`",
            f"- Score: `{payload['score']}/100`",
            "",
            "## Tests",
            f"- Total: `{payload['tests']['tests_total']}`",
            f"- Passed: `{payload['tests']['tests_passed']}`",
            f"- Failed: `{payload['tests']['tests_failed']}`",
            f"- Duration (s): `{payload['tests']['execution_time_seconds']}`",
            "",
            "## Coverage",
            f"- Line coverage: `{payload['coverage']['line_coverage_pct']}`",
            f"- Branch coverage: `{payload['coverage']['branch_coverage_pct']}`",
            f"- Tool: `{payload['coverage']['tool']}`",
            "",
            "## Static Metrics",
            f"- File count: `{payload['static_metrics']['file_count']}`",
            f"- LOC: `{payload['static_metrics']['loc']}`",
            f"- Has README: `{payload['static_metrics']['has_readme']}`",
            f"- Large files: `{len(payload['static_metrics']['large_files'])}`",
            "",
            "## Summary",
            payload["summary"],
            "",
        ]
    )
    md_path.write_text(content, encoding="utf-8")
    return md_path


if __name__ == "__main__":
    raise SystemExit(main())
