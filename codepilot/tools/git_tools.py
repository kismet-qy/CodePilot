"""
Git Tools - git operations for CodePilot tasks.

Handles:
  - Ensuring a directory is a git repo (init if needed)
  - Creating baseline commits
  - Generating diffs
  - Safe git operations (no destructive commands)
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional


class GitManager:
    """Safe git operations for task tracking."""

    def __init__(self, repo_path: Path) -> None:
        self.repo_path = repo_path.resolve()

    def is_git_repo(self) -> bool:
        """Check if the directory is a git repository."""
        git_dir = self.repo_path / ".git"
        return git_dir.exists()

    def ensure_git_repo(self) -> bool:
        """
        Ensure the directory is a git repo.
        If not, git init and create an initial commit.
        Returns True if a new repo was created.
        """
        if self.is_git_repo():
            return False

        self._run_git("init")
        # Create .gitignore if it doesn't exist
        gitignore = self.repo_path / ".gitignore"
        if not gitignore.exists():
            gitignore.write_text(
                "__pycache__/\n*.pyc\n.venv/\nvenv/\n.pytest_cache/\n"
                ".codepilot/\nruns/\n",
                encoding="utf-8",
            )
        self._run_git("add", "-A")
        self._run_git("config", "user.email", "codepilot@local")
        self._run_git("config", "user.name", "CodePilot")
        return True

    def commit_baseline(self, message: str = "baseline") -> bool:
        """
        Commit the current state as a baseline.
        Returns True if a commit was created.
        """
        self._run_git("add", "-A")
        result = self._run_git("commit", "-m", message, check=False)
        return result.returncode == 0

    def get_diff(self, staged: bool = False) -> Optional[str]:
        """
        Get git diff of current changes.
        Returns the diff text or None if no changes.
        """
        args = ["diff"]
        if staged:
            args.append("--staged")

        result = self._run_git(*args, check=False)
        output = result.stdout.strip()
        return output if output else None

    def get_status(self) -> str:
        """Get git status output."""
        result = self._run_git("status", "--short")
        return result.stdout.strip()

    def _run_git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        """Run a git command in the repo directory."""
        cmd = ["git"] + list(args)
        return subprocess.run(
            cmd,
            cwd=str(self.repo_path),
            capture_output=True,
            text=True,
            check=check,
        )
