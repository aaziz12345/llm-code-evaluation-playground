"""Repository cloning service."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

_GITHUB_URL_PATTERN = re.compile(
    r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$"
)


class RepoCloneError(RuntimeError):
    """Raised when repository cloning fails."""


class RepoCloner:
    """Clone Git repositories into temporary folders."""

    def __init__(self, timeout_seconds: int = 120) -> None:
        self.timeout_seconds = timeout_seconds

    def clone(self, repo_url: str) -> Path:
        """Clone a GitHub repo URL and return local path."""
        if not _GITHUB_URL_PATTERN.match(repo_url):
            raise RepoCloneError(f"Invalid GitHub repository URL: {repo_url}")

        temp_root = Path(tempfile.mkdtemp(prefix="llm-eval-"))
        repo_name = self._extract_repo_name(repo_url)
        target_path = temp_root / repo_name

        cmd = ["git", "clone", "--depth", "1", repo_url, str(target_path)]
        logger.info("Cloning repository", extra={"repo_url": repo_url, "path": str(target_path)})

        try:
            subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except FileNotFoundError as exc:
            self._safe_cleanup(temp_root)
            raise RepoCloneError("git binary is unavailable in runtime environment") from exc
        except subprocess.TimeoutExpired as exc:
            self._safe_cleanup(temp_root)
            raise RepoCloneError(
                f"Repository clone timed out after {self.timeout_seconds}s"
            ) from exc
        except subprocess.CalledProcessError as exc:
            self._safe_cleanup(temp_root)
            stderr = (exc.stderr or "").strip()
            raise RepoCloneError(f"Failed to clone repository: {stderr}") from exc

        return target_path

    @staticmethod
    def _extract_repo_name(repo_url: str) -> str:
        clean_url = repo_url[:-1] if repo_url.endswith("/") else repo_url
        base = clean_url.split("/")[-1]
        return base[:-4] if base.endswith(".git") else base

    @staticmethod
    def _safe_cleanup(path: Path) -> None:
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
