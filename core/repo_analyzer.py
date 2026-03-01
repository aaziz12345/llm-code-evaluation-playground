"""Repository analysis heuristics."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class RepoAnalyzer:
    """Detect project characteristics from repository files."""

    def analyze(self, repo_path: Path) -> dict[str, Any]:
        """Return language and testing metadata."""
        language = self._detect_language(repo_path)
        has_tests, framework = self._detect_tests(repo_path, language)

        metadata: dict[str, Any] = {
            "language": language,
            "has_tests": has_tests,
            "test_framework": framework,
        }
        logger.info("Repository analyzed", extra=metadata)
        return metadata

    @staticmethod
    def _detect_language(repo_path: Path) -> str:
        if (repo_path / "requirements.txt").exists() or (repo_path / "pyproject.toml").exists():
            return "python"

        if (repo_path / "package.json").exists():
            return "node"

        if list(repo_path.rglob("*.csproj")):
            return "dotnet"

        return "unknown"

    def _detect_tests(self, repo_path: Path, language: str) -> tuple[bool, str]:
        if language == "python":
            test_dirs = ["tests", "test"]
            has_tests = any((repo_path / d).exists() for d in test_dirs)
            if not has_tests:
                has_tests = any(repo_path.rglob("test_*.py")) or any(repo_path.rglob("*_test.py"))
            return has_tests, "pytest" if has_tests else "unknown"

        if language == "node":
            package_json = repo_path / "package.json"
            if package_json.exists():
                content = package_json.read_text(encoding="utf-8", errors="ignore")
                has_script = '"test"' in content
                if "jest" in content:
                    return has_script, "jest"
                if "mocha" in content:
                    return has_script, "mocha"
                return has_script, "npm-test" if has_script else "unknown"
            return False, "unknown"

        if language == "dotnet":
            test_projects = [p for p in repo_path.rglob("*.csproj") if "test" in p.name.lower()]
            return bool(test_projects), "dotnet-test" if test_projects else "unknown"

        # Fallback generic test folder heuristic.
        has_tests = any((repo_path / name).exists() for name in ("tests", "__tests__", "spec"))
        return has_tests, "unknown"
