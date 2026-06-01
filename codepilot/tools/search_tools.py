"""
Search Tools - grep and glob file search for CodePilot.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any


def get_schemas() -> list[dict[str, Any]]:
    """Return tool schemas for search operations in OpenAI function-calling format."""
    return [
        {
            "type": "function",
            "function": {
                "name": "grep",
                "description": "Search file contents using a regex pattern.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {
                            "type": "string",
                            "description": "The regex pattern to search for",
                        },
                        "path": {
                            "type": "string",
                            "description": "Directory or file to search in (default: repo root)",
                        },
                    },
                    "required": ["pattern"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "glob",
                "description": "Find files matching a glob pattern.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {
                            "type": "string",
                            "description": "The glob pattern (e.g., **/*.py, src/**/*.ts)",
                        },
                    },
                    "required": ["pattern"],
                },
            },
        },
    ]


def execute_grep(repo_path: Path, args: dict[str, Any]) -> str:
    """Execute a grep tool call."""
    pattern = args.get("pattern", "")
    path_str = args.get("path", ".")

    # Try system grep first
    try:
        result = subprocess.run(
            ["grep", "-rn", "--include=*.py", "--include=*.txt", "--include=*.md",
             "--include=*.json", "--include=*.toml", "--include=*.yaml", "--include=*.yml",
             pattern, path_str],
            cwd=str(repo_path),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.stdout.strip():
            return result.stdout[:10000]
    except FileNotFoundError:
        pass

    # Python fallback
    try:
        search_path = (repo_path / path_str).resolve() if path_str != "." else repo_path.resolve()
        if not search_path.exists():
            return f"Error: path not found: {path_str}"

        matches = []
        text_extensions = {".py", ".txt", ".md", ".json", ".toml", ".yaml", ".yml", ".cfg", ".ini", ".rst"}
        for f in search_path.rglob("*"):
            if f.is_file() and f.suffix in text_extensions:
                try:
                    text = f.read_text(encoding="utf-8")
                    for i, line in enumerate(text.split("\n"), 1):
                        if re.search(pattern, line):
                            rel = f.relative_to(repo_path)
                            matches.append(f"{rel}:{i}: {line.strip()[:200]}")
                except Exception:
                    pass
        return "\n".join(matches[:50]) or "(no matches)"
    except Exception as e:
        return f"Error searching: {e}"


_EXCLUDED_DIRS = {".git", ".venv", ".venv-smoke", "venv", "env",
                  "__pycache__", ".pytest_cache", "site-packages",
                  "dist", "build", "node_modules", ".tox", ".eggs"}


def _is_excluded_path(path: Path) -> bool:
    """Check if any component of the path is in the excluded dirs set."""
    return any(part in _EXCLUDED_DIRS for part in path.parts)


def execute_glob(repo_path: Path, args: dict[str, Any]) -> str:
    """Execute a glob tool call."""
    pattern = args.get("pattern", "**/*")
    try:
        matches = sorted(
            str(p.relative_to(repo_path))
            for p in repo_path.glob(pattern)
            if (not p.name.startswith(".")
                and ".git" not in str(p)
                and not _is_excluded_path(p))
        )
        return "\n".join(matches[:100]) or "(no matches)"
    except Exception as e:
        return f"Error in glob: {e}"
