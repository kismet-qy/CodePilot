"""
File Tools - read and write file operations for CodePilot.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def get_schemas() -> list[dict[str, Any]]:
    """Return tool schemas for file operations in OpenAI function-calling format."""
    return [
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read a file from the filesystem with optional offset and limit.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Path to the file (relative to repo root)",
                        },
                        "offset": {
                            "type": "integer",
                            "description": "Line offset to start reading from",
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of lines to read",
                        },
                    },
                    "required": ["file_path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "write_file",
                "description": "Write content to a file (creates parent directories if needed).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Path to the file (relative to repo root)",
                        },
                        "content": {
                            "type": "string",
                            "description": "Content to write to the file",
                        },
                    },
                    "required": ["file_path", "content"],
                },
            },
        },
    ]


def execute_read_file(repo_path: Path, args: dict[str, Any]) -> str:
    """Execute a read_file tool call."""
    file_path = args.get("file_path", "")
    full_path = (repo_path / file_path).resolve()
    try:
        full_path.relative_to(repo_path.resolve())
    except ValueError:
        return f"Error: path '{file_path}' is outside repository"

    if not full_path.exists():
        suggestion = ""
        try:
            basename = Path(file_path).name
            from .search_tools import _is_excluded_path
            candidates = [
                str(p.relative_to(repo_path.resolve()))
                for p in repo_path.resolve().rglob(basename)
                if p.is_file() and not _is_excluded_path(p)
            ]
            if len(candidates) == 1 and candidates[0] != file_path:
                suggestion = f". Did you mean {candidates[0]}?"
        except Exception:
            pass
        return f"Error: file not found: {file_path}{suggestion}"

    try:
        content = full_path.read_text(encoding="utf-8")
        offset = args.get("offset", 0)
        limit = args.get("limit")
        lines = content.split("\n")
        if limit:
            lines = lines[offset:offset + limit]
        elif offset:
            lines = lines[offset:]
        return "\n".join(lines)
    except Exception as e:
        return f"Error reading file: {e}"


def execute_write_file(repo_path: Path, args: dict[str, Any]) -> str:
    """Execute a write_file tool call."""
    file_path = args.get("file_path", "")
    content = args.get("content", "")
    full_path = (repo_path / file_path).resolve()
    try:
        full_path.relative_to(repo_path.resolve())
    except ValueError:
        return f"Error: path '{file_path}' is outside repository"

    try:
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")
        return f"File written: {file_path} ({len(content)} chars)"
    except Exception as e:
        return f"Error writing file: {e}"
