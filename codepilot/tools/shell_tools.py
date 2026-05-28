"""
Shell Tools - bash command execution for CodePilot.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


def get_schemas() -> list[dict[str, Any]]:
    """Return tool schemas for shell operations in OpenAI function-calling format."""
    return [
        {
            "type": "function",
            "function": {
                "name": "bash",
                "description": (
                    "Run a shell command in the repository directory. "
                    "Use for running tests, installing packages, checking git status, etc."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "description": "The shell command to execute",
                        },
                    },
                    "required": ["command"],
                },
            },
        },
    ]


def execute_bash(repo_path: Path, args: dict[str, Any]) -> str:
    """Execute a bash tool call."""
    command = args.get("command", "")
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=str(repo_path),
            capture_output=True,
            text=True,
            timeout=120,
        )
        output = result.stdout
        if result.stderr:
            output += "\n[stderr]\n" + result.stderr
        return output[:10000] or f"(exit code: {result.returncode})"
    except subprocess.TimeoutExpired:
        return "Error: command timed out (120s)"
    except Exception as e:
        return f"Error running command: {e}"
