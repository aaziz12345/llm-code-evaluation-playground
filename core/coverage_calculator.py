"""Coverage calculation service with graceful fallback behavior."""

from __future__ import annotations

import logging
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from core.models import CoverageResult

logger = logging.getLogger(__name__)


class CoverageCalculator:
    """Compute line and branch coverage for supported project types."""

    def __init__(self, timeout_seconds: int = 900) -> None:
        self.timeout_seconds = timeout_seconds

    def calculate(self, repo_path: Path, language: str) -> CoverageResult:
        try:
            if language == "python":
                return self._python_coverage(repo_path)
            if language == "node":
                return self._node_coverage(repo_path)
            if language == "dotnet":
                return self._dotnet_coverage(repo_path)
        except RuntimeError as exc:
            logger.warning("Coverage skipped", extra={"reason": str(exc), "language": language})
            return CoverageResult(
                line_coverage_pct=None,
                branch_coverage_pct=None,
                tool=None,
                available=False,
                details=str(exc),
            )

        return CoverageResult(
            line_coverage_pct=None,
            branch_coverage_pct=None,
            tool=None,
            available=False,
            details="Coverage unsupported for unknown project type",
        )

    def _python_coverage(self, repo_path: Path) -> CoverageResult:
        cmd = [
            "python",
            "-m",
            "pytest",
            "--cov=.",
            "--cov-branch",
            "--cov-report=term",
            "-q",
        ]
        result = self._run(cmd, repo_path)
        if result.returncode not in (0, 1):
            return self._missing("pytest-cov", result.stderr)

        text = f"{result.stdout}\n{result.stderr}"
        line = _find_float(r"total\s+\d+\s+\d+\s+(\d+)%", text.lower())
        branch = _find_float(r"total\s+\d+\s+\d+\s+(\d+)%\s+(\d+)%", text.lower(), group=2)

        return CoverageResult(
            line_coverage_pct=line,
            branch_coverage_pct=branch,
            tool="pytest-cov",
            available=line is not None,
            details="" if line is not None else "Could not parse pytest-cov output",
        )

    def _node_coverage(self, repo_path: Path) -> CoverageResult:
        cmd = ["npm", "test", "--", "--coverage", "--ci"]
        result = self._run(cmd, repo_path)
        if result.returncode not in (0, 1):
            return self._missing("nyc/jest", result.stderr)

        text = f"{result.stdout}\n{result.stderr}".lower()
        line = _find_float(r"lines\s*:\s*(\d+(?:\.\d+)?)%", text)
        branch = _find_float(r"branches\s*:\s*(\d+(?:\.\d+)?)%", text)

        return CoverageResult(
            line_coverage_pct=line,
            branch_coverage_pct=branch,
            tool="jest/nyc",
            available=line is not None,
            details="" if line is not None else "Could not parse Node coverage output",
        )

    def _dotnet_coverage(self, repo_path: Path) -> CoverageResult:
        cmd = ["dotnet", "test", '--collect:XPlat Code Coverage', "--nologo", "--verbosity", "minimal"]
        result = self._run(cmd, repo_path)
        if result.returncode not in (0, 1):
            return self._missing("coverlet", result.stderr)

        coverage_files = list(repo_path.rglob("coverage.cobertura.xml"))
        if not coverage_files:
            return self._missing("coverlet", "coverage.cobertura.xml not found")

        latest = max(coverage_files, key=lambda p: p.stat().st_mtime)
        try:
            root = ET.fromstring(latest.read_text(encoding="utf-8", errors="ignore"))
            line_rate = float(root.attrib.get("line-rate", "0")) * 100
            branch_rate = float(root.attrib.get("branch-rate", "0")) * 100
            return CoverageResult(
                line_coverage_pct=round(line_rate, 2),
                branch_coverage_pct=round(branch_rate, 2),
                tool="coverlet",
                available=True,
                details=f"Parsed {latest}",
            )
        except Exception as exc:  # noqa: BLE001
            return self._missing("coverlet", f"Failed to parse Cobertura XML: {exc}")

    def _run(self, cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        logger.info("Running coverage command", extra={"cmd": " ".join(cmd)})
        try:
            return subprocess.run(
                cmd,
                cwd=str(cwd),
                check=False,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError(f"Coverage command failed: {' '.join(cmd)}") from exc

    @staticmethod
    def _missing(tool: str, details: str) -> CoverageResult:
        return CoverageResult(
            line_coverage_pct=None,
            branch_coverage_pct=None,
            tool=tool,
            available=False,
            details=details.strip()[:300],
        )


def _find_float(pattern: str, text: str, group: int = 1) -> float | None:
    match = re.search(pattern, text)
    if not match:
        return None
    return round(float(match.group(group)), 2)
