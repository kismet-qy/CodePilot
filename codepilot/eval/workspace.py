"""
Eval Workspace - isolated working copies for benchmark tasks.

Ensures benchmark runs never pollute the original examples/ repos.
Each task gets a fresh copy in runs/eval_workspaces/<task_id>/repo/.
"""

from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path


def _remove_readonly(func, path, excinfo):
    """Handle read-only files on Windows during rmtree."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def prepare_eval_workspace(task_id: str, source_repo: Path, runs_dir: Path) -> Path:
    """
    Create a clean workspace copy of a repo for an eval task.

    1. Delete old workspace at runs/eval_workspaces/<task_id>/
    2. Copy source_repo to runs/eval_workspaces/<task_id>/repo/
    3. Return the workspace repo path

    Args:
        task_id: Unique task identifier
        source_repo: Path to the original examples/ repo
        runs_dir: Path to the runs/ directory

    Returns:
        Path to the copied repo ready for the agent to work on
    """
    workspace_root = (runs_dir / "eval_workspaces" / task_id).resolve()
    workspace_repo = workspace_root / "repo"

    # Remove old workspace
    if workspace_root.exists():
        shutil.rmtree(workspace_root, onerror=_remove_readonly)

    # Copy source repo to workspace
    source = source_repo.resolve()
    workspace_repo.parent.mkdir(parents=True, exist_ok=True)

    def _ignore_pycache(directory: str, contents: list[str]) -> list[str]:
        return [
            name for name in contents
            if name in ("__pycache__", ".pytest_cache", ".git", ".codepilot",
                         ".venv", "venv", "node_modules")
        ]

    shutil.copytree(str(source), str(workspace_repo), ignore=_ignore_pycache)

    return workspace_repo


def prepare_run_workspace(task_id: str, source_repo: Path, runs_dir: Path) -> Path:
    """
    Create an isolated workspace for a run command. Same as eval workspace but
    uses runs/run_workspaces/ prefix.
    """
    workspace_root = (runs_dir / "run_workspaces" / task_id).resolve()
    workspace_repo = workspace_root / "repo"

    if workspace_root.exists():
        shutil.rmtree(workspace_root, onerror=_remove_readonly)

    source = source_repo.resolve()
    workspace_repo.parent.mkdir(parents=True, exist_ok=True)

    def _ignore(directory: str, contents: list[str]) -> list[str]:
        return [n for n in contents
                if n in ("__pycache__", ".pytest_cache", ".git", ".codepilot", ".venv", "venv", "node_modules")]

    shutil.copytree(str(source), str(workspace_repo), ignore=_ignore)
    return workspace_repo


def is_examples_repo(repo_path: Path) -> bool:
    """Check if a repo path is under the examples/ directory."""
    resolved = repo_path.resolve()
    parts = resolved.parts
    return "examples" in parts


def check_baseline_guard(repo_path: Path) -> dict:
    """Check that an examples repo still contains its expected bug. Returns {ok, message}."""
    from .baseline_checker import check_buggy_baseline
    repo_name = repo_path.name
    result = check_buggy_baseline(repo_path, repo_name)
    return result
