"""Test execution service for supported project types."""

from __future__ import annotations

import logging
import re
import subprocess
import time
from pathlib import Path

from core.models import TestRunResult

logger = logging.getLogger(__name__)


class TestRunner:
    """Install dependencies and execute tests."""

    def __init__(self, timeout_seconds: int = 900) -> None:
        self.timeout_seconds = timeout_seconds

    def run(self, repo_path: Path, language: str) -> TestRunResult:
        """Execute project tests and return normalized result."""
        if language == "python":
            self._install_python_dependencies(repo_path)
            return self._execute_and_parse(["python", "-m", "pytest", "-q"], repo_path, language)

        if language == "node":
            self._run_cmd(["npm", "install"], repo_path)
            return self._execute_and_parse(["npm", "test", "--", "--ci"], repo_path, language)

        if language == "dotnet":
            return self._execute_and_parse(["dotnet", "test", "--nologo", "--verbosity", "minimal"], repo_path, language)

        logger.warning("Unsupported language for tests", extra={"language": language})
        return TestRunResult(
            command="",
            exit_code=1,
            tests_total=0,
            tests_failed=0,
            tests_passed=0,
            execution_time_seconds=0.0,
            stderr="Unsupported project type",
        )

    def _install_python_dependencies(self, repo_path: Path) -> None:
        requirements = repo_path / "requirements.txt"
        pyproject = repo_path / "pyproject.toml"

        if requirements.exists():
            self._run_cmd(["python", "-m", "pip", "install", "-r", "requirements.txt"], repo_path)
            return

        if pyproject.exists():
            # Best-effort fallback when requirements.txt is not provided.
            self._run_cmd(["python", "-m", "pip", "install", "."], repo_path)

    def _run_cmd(self, cmd: list[str], cwd: Path) -> None:
        logger.info("Running setup command", extra={"cmd": " ".join(cmd)})
        try:
            subprocess.run(
                cmd,
                cwd=str(cwd),
                check=True,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"Command timed out: {' '.join(cmd)}") from exc
        except subprocess.CalledProcessError as exc:
            stderr = (exc.stderr or "").strip()
            raise RuntimeError(f"Command failed: {' '.join(cmd)} :: {stderr}") from exc

    def _execute_and_parse(self, cmd: list[str], cwd: Path, language: str) -> TestRunResult:
        start = time.perf_counter()
        timeout_hit = False

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(cwd),
                check=False,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
            exit_code = proc.returncode
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
        except subprocess.TimeoutExpired as exc:
            timeout_hit = True
            exit_code = 124
            stdout = exc.stdout or ""
            stderr = (exc.stderr or "") + "\nTest execution timed out"

        elapsed = time.perf_counter() - start
        total, failed = self._parse_test_counts(language, stdout + "\n" + stderr)

        result = TestRunResult(
            command=" ".join(cmd),
            exit_code=exit_code,
            tests_total=total,
            tests_failed=failed,
            tests_passed=max(total - failed, 0),
            execution_time_seconds=round(elapsed, 3),
            stdout=stdout,
            stderr=stderr,
            timeout=timeout_hit,
        )
        logger.info(
            "Test run complete",
            extra={
                "exit_code": result.exit_code,
                "total": result.tests_total,
                "failed": result.tests_failed,
                "duration": result.execution_time_seconds,
            },
        )
        return result

    @staticmethod
    def _parse_test_counts(language: str, output: str) -> tuple[int, int]:
        text = output.lower()

        if language == "python":
            passed = _find_int(r"(\d+)\s+passed", text)
            failed = _find_int(r"(\d+)\s+failed", text)
            total = passed + failed
            return total, failed

        if language == "node":
            total = _find_int(r"(\d+)\s+total", text)
            failed = _find_int(r"(\d+)\s+failed", text)
            if total == 0:
                passed = _find_int(r"(\d+)\s+passed", text)
                total = passed + failed
            return total, failed

        if language == "dotnet":
            total = _find_int(r"total:\s*(\d+)", text)
            failed = _find_int(r"failed:\s*(\d+)", text)
            return total, failed

        return 0, 0


def _find_int(pattern: str, text: str) -> int:
    match = re.search(pattern, text)
    if not match:
        return 0
    return int(match.group(1))
