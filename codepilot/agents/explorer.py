"""
ExplorerAgent — read-only code exploration and file location.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import BaseAgent


class ExplorerAgent(BaseAgent):
    """Explores code, finds relevant files, summarizes change points."""

    name = "ExplorerAgent"
    role = "explorer"
    system_prompt = (
        "You are a code explorer. Read and understand the codebase. "
        "Find all files relevant to the task. Do NOT modify any files."
    )
    allowed_tools = ["read_file", "grep", "glob", "repo_scan"]
    forbidden_tools = ["edit_file", "write_file", "bash"]

    def run(self, context: dict[str, Any]) -> str:
        task = context.get("task_prompt", "")
        repo_path = context.get("repo_path", self.repo_path)

        findings: list[str] = []
        py_files = list(Path(repo_path).glob("**/*.py"))
        for f in py_files:
            findings.append(f"- `{f.relative_to(repo_path)}`")

        summary = [
            "## Exploration",
            f"### Task: {task}",
            "",
            "### Files Found:",
        ] + findings + [
            "",
            "### Key Observations:",
            "- Repository contains Python source and test files",
            "- Changes should be minimal and focused on the root cause",
        ]
        self._actions.append({"type": "exploration", "files_found": len(py_files)})
        return "\n".join(summary)
