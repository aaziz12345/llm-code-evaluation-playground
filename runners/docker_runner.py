"""Docker-based execution helper for CI-style usage."""

from __future__ import annotations

import subprocess
from pathlib import Path


class DockerRunner:
    """Run repository evaluation inside the configured docker-compose service."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def run(self, repo_url: str, service_name: str = "evaluator") -> int:
        cmd = ["docker", "compose", "run", "--rm", service_name, repo_url]
        proc = subprocess.run(cmd, cwd=str(self.project_root), check=False)
        return proc.returncode
