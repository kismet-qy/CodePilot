"""
TesterAgent — runs tests and summarizes failures.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from .base import BaseAgent


class TesterAgent(BaseAgent):
    """Runs tests and analyzes results."""

    name = "TesterAgent"
    role = "tester"
    system_prompt = (
        "You are a QA engineer. Run the test command, capture output, "
        "and summarize failures clearly. Do NOT modify any code."
    )
    allowed_tools = ["bash", "test_runner", "read_file"]
    forbidden_tools = ["edit_file", "write_file"]

    def run(self, context: dict[str, Any]) -> str:
        test_command = context.get("test_command", "pytest")
        repo_path = context.get("repo_path", self.repo_path)

        try:
            result = subprocess.run(
                test_command, shell=True, cwd=str(repo_path),
                capture_output=True, text=True, timeout=120,
            )
            stdout = result.stdout or ""
            stderr = result.stderr or ""
            passed = result.returncode == 0

            lines = [
                "## Test Results",
                f"**Status**: {'PASSED' if passed else 'FAILED'}",
                f"**Exit Code**: {result.returncode}",
            ]
            if not passed and stderr:
                fail_lines = [l for l in stderr.split("\n") if "FAIL" in l or "Error" in l or "assert" in l]
                lines.append("\n### Failures:")
                for fl in fail_lines[:10]:
                    lines.append(f"- {fl.strip()[:200]}")
            self._actions.append({"type": "test_run", "passed": passed})
            return "\n".join(lines)
        except Exception as e:
            self._actions.append({"type": "test_error", "error": str(e)})
            return f"## Test Error\n{e}"
