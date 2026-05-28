"""
Test Runner - executes test commands and captures output.

Supports:
  - pytest and python -m pytest
  - Custom test commands
  - Output capture to structured report
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any


class TestRunner:
    """Executes test commands and returns structured results."""

    def run(self, test_command: str, cwd: Path) -> dict[str, Any]:
        """
        Run a test command and return results.

        Returns:
            {
                "success": bool,
                "exit_code": int,
                "stdout": str,
                "stderr": str,
                "duration_ms": int,
                "command": str,
            }
        """
        start = time.time()

        try:
            result = subprocess.run(
                test_command,
                shell=True,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                timeout=300,  # 5 minute timeout
            )
            duration_ms = int((time.time() - start) * 1000)
            return {
                "success": result.returncode == 0,
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "duration_ms": duration_ms,
                "command": test_command,
            }
        except subprocess.TimeoutExpired:
            duration_ms = int((time.time() - start) * 1000)
            return {
                "success": False,
                "exit_code": -1,
                "stdout": "",
                "stderr": f"Test timed out after 300 seconds",
                "duration_ms": duration_ms,
                "command": test_command,
            }
        except FileNotFoundError:
            duration_ms = int((time.time() - start) * 1000)
            return {
                "success": False,
                "exit_code": -1,
                "stdout": "",
                "stderr": f"Command not found: {test_command.split()[0]}",
                "duration_ms": duration_ms,
                "command": test_command,
            }

    def format_report(self, result: dict[str, Any]) -> str:
        """Format test results as a markdown report."""
        status = "PASSED" if result["success"] else "FAILED"
        lines = [
            f"# Test Report",
            f"",
            f"## Status: {status}",
            f"",
            f"- **Command**: `{result['command']}`",
            f"- **Exit Code**: {result['exit_code']}",
            f"- **Duration**: {result['duration_ms']}ms",
            f"",
        ]

        if result.get("stdout"):
            lines.append("## stdout")
            lines.append("```")
            lines.append(result["stdout"][:10000])  # Truncate
            lines.append("```")
            lines.append("")

        if result.get("stderr"):
            lines.append("## stderr")
            lines.append("```")
            lines.append(result["stderr"][:10000])
            lines.append("```")
            lines.append("")

        return "\n".join(lines)
