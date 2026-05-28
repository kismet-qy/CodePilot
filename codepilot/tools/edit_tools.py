"""
Edit Tools v0.2.1 — Robust Edit Engine with 6-level fallback for LLM-generated patches.
"""

from __future__ import annotations

import difflib
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def get_schemas() -> list[dict[str, Any]]:
    """Return tool schemas for edit operations."""
    return [
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": (
                    "Edit a file by replacing old_string with new_string. "
                    "Supports fuzzy matching when exact match fails."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Path to the file (relative to repo root)",
                        },
                        "old_string": {
                            "type": "string",
                            "description": "The text to replace (can be approximate)",
                        },
                        "new_string": {
                            "type": "string",
                            "description": "The replacement text",
                        },
                        "function_name": {
                            "type": "string",
                            "description": "Optional: name of function to replace entirely",
                        },
                        "full_new_content": {
                            "type": "string",
                            "description": "Optional: complete new file content",
                        },
                        "allow_fuzzy": {
                            "type": "boolean",
                            "description": "Allow fuzzy matching (default true)",
                        },
                        "allow_whole_file_fallback": {
                            "type": "boolean",
                            "description": "Allow whole-file replacement (default false)",
                        },
                    },
                    "required": ["file_path", "old_string", "new_string"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "apply_patch",
                "description": "Apply a unified diff patch to the repository.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "patch_text": {
                            "type": "string",
                            "description": "The unified diff patch text to apply",
                        },
                    },
                    "required": ["patch_text"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "replace_function",
                "description": "Replace an entire Python function body by name. Preferred for Python fixes.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path to the .py file",
                        },
                        "function_name": {
                            "type": "string",
                            "description": "Name of the function to replace",
                        },
                        "new_function_code": {
                            "type": "string",
                            "description": "Complete new function code including def line and body",
                        },
                    },
                    "required": ["path", "function_name", "new_function_code"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "replace_lines",
                "description": "Replace a specific line range in a file with new code.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path to the file",
                        },
                        "start_line": {
                            "type": "integer",
                            "description": "First line to replace (1-indexed)",
                        },
                        "end_line": {
                            "type": "integer",
                            "description": "Last line to replace (1-indexed)",
                        },
                        "new_code": {
                            "type": "string",
                            "description": "New code to insert in place of the line range",
                        },
                    },
                    "required": ["path", "start_line", "end_line", "new_code"],
                },
            },
        },
    ]


# ============================================================
# Robust edit_file
# ============================================================

def robust_edit_file(
    repo_path: Path,
    file_path: str,
    old_string: str = "",
    new_string: str = "",
    function_name: str = "",
    full_new_content: str = "",
    allow_fuzzy: bool = False,
    allow_whole_file_fallback: bool = False,
) -> dict[str, Any]:
    """Edit a file using 6-level fallback. Returns structured result."""

    full_path = (repo_path / file_path).resolve()
    try:
        full_path.relative_to(repo_path.resolve())
    except ValueError:
        return {"success": False, "edit_method": "failed", "changed": False,
                "similarity": 0.0, "message": f"Path '{file_path}' outside repository"}

    if not full_path.exists():
        return {"success": False, "edit_method": "failed", "changed": False,
                "similarity": 0.0, "message": f"File not found: {file_path}"}

    try:
        content = full_path.read_text(encoding="utf-8")
    except Exception as e:
        return {"success": False, "edit_method": "failed", "changed": False,
                "similarity": 0.0, "message": f"Error reading file: {e}"}

    if not old_string and not function_name and not full_new_content:
        return {"success": False, "edit_method": "failed", "changed": False,
                "similarity": 0.0, "message": "No edit target provided (old_string, function_name, or full_new_content required)"}

    # Guard: no-op edit
    if old_string and new_string and old_string.strip() == new_string.strip():
        return {"success": False, "edit_method": "failed", "changed": False,
                "similarity": 0.0, "message": "old_string equals new_string — this is a no-op edit. Provide different strings."}

    # Level 1: exact_match
    if old_string and old_string in content:
        new_content = content.replace(old_string, new_string, 1)
        full_path.write_text(new_content, encoding="utf-8")
        return {"success": True, "edit_method": "exact_match", "changed": True,
                "similarity": 1.0, "message": f"Exact match: replaced {len(old_string)} chars in {file_path}"}

    # Level 2: stripped_match (always available)
    if old_string:
        old_stripped = old_string.strip()
        new_stripped = new_string.strip()
        content_lines = content.split("\n")
        for i, line in enumerate(content_lines):
            if line.strip() == old_stripped:
                content_lines[i] = line.replace(line.strip(), new_stripped, 1)
                full_path.write_text("\n".join(content_lines), encoding="utf-8")
                return {"success": True, "edit_method": "stripped_match", "changed": True,
                        "similarity": 0.99, "message": f"Stripped match at line {i + 1} in {file_path}"}

    # Level 3: whitespace_normalized_match
    if old_string:
        match = _whitespace_normalized_match(content, old_string, new_string)
        if match["found"]:
            full_path.write_text(match["result"], encoding="utf-8")
            return {"success": True, "edit_method": "whitespace_normalized_match", "changed": True,
                    "similarity": match.get("similarity", 0.9),
                    "message": f"Whitespace-normalized match in {file_path}"}

    # Level 4: line_window_fuzzy_match (requires allow_fuzzy)
    if allow_fuzzy and old_string:
        match = _line_window_fuzzy_match(content, old_string, new_string)
        if match["found"] and match.get("similarity", 0) >= 0.82:
            full_path.write_text(match["result"], encoding="utf-8")
            return {"success": True, "edit_method": "line_window_fuzzy_match", "changed": True,
                    "similarity": match["similarity"],
                    "message": f"Fuzzy line-window match (similarity={match['similarity']:.2f}) in {file_path}"}

    # Level 5: function_block_match (requires allow_fuzzy)
    if allow_fuzzy and function_name:
        match = _function_block_match(content, function_name, new_string, old_string)
        if match["found"]:
            full_path.write_text(match["result"], encoding="utf-8")
            return {"success": True, "edit_method": "function_block_match", "changed": True,
                    "similarity": match.get("similarity", 0.9),
                    "message": f"Function block match for '{function_name}' in {file_path}"}

    # Level 6: whole_file_fallback
    if allow_whole_file_fallback and full_new_content:
        if len(full_new_content) < 100 * 1024:  # 100KB limit
            full_path.write_text(full_new_content, encoding="utf-8")
            return {"success": True, "edit_method": "whole_file_fallback", "changed": True,
                    "similarity": 0.5,
                    "message": f"Whole file replaced: {file_path} ({len(full_new_content)} chars)"}

    return {"success": False, "edit_method": "failed", "changed": False,
            "similarity": 0.0,
            "message": f"All edit methods failed for {file_path}. old_string not found with any matching strategy."}


# ============================================================
# Fallback matchers
# ============================================================

def _whitespace_normalized_match(content: str, old_string: str, new_string: str) -> dict[str, Any]:
    """Match after normalizing whitespace (collapse spaces, normalize newlines)."""
    def normalize(s: str) -> str:
        return re.sub(r'\s+', ' ', s).strip()

    old_norm = normalize(old_string)
    lines = content.split("\n")
    for i, line in enumerate(lines):
        if normalize(line) == old_norm:
            old_indent = len(line) - len(line.lstrip())
            new_indented = _reindent(new_string, old_indent)
            lines[i] = new_indented
            return {"found": True, "result": "\n".join(lines), "similarity": 0.95}
    return {"found": False, "result": content, "similarity": 0.0}


def _line_window_fuzzy_match(content: str, old_string: str, new_string: str) -> dict[str, Any]:
    """Match by finding the most similar window of lines in the file."""
    old_lines = old_string.strip().split("\n")
    content_lines = content.split("\n")

    if len(old_lines) == 0:
        return {"found": False, "result": content, "similarity": 0.0}

    best_sim = 0.0
    best_idx = -1
    window = len(old_lines)

    for i in range(len(content_lines) - window + 1):
        window_text = "\n".join(content_lines[i:i + window])
        sim = difflib.SequenceMatcher(None, old_string.strip(), window_text.strip()).ratio()
        if sim > best_sim:
            best_sim = sim
            best_idx = i

    if best_sim >= 0.82 and best_idx >= 0:
        # Preserve indentation of first matched line
        old_indent = len(content_lines[best_idx]) - len(content_lines[best_idx].lstrip())
        new_lines_adj = []
        for j, nl in enumerate(new_string.strip().split("\n")):
            if j == 0:
                new_lines_adj.append(" " * old_indent + nl.lstrip())
            else:
                new_lines_adj.append(nl)
        content_lines[best_idx:best_idx + window] = new_lines_adj
        return {"found": True, "result": "\n".join(content_lines), "similarity": best_sim}

    return {"found": False, "result": content, "similarity": best_sim}


def _function_block_match(content: str, func_name: str, new_string: str, old_string: str = "") -> dict[str, Any]:
    """Match and replace a Python function block by name."""
    pattern = rf'^(\s*)def\s+{re.escape(func_name)}\s*\([^)]*\)\s*:'
    match = re.search(pattern, content, re.MULTILINE)
    if not match:
        return {"found": False, "result": content, "similarity": 0.0}

    indent = match.group(1)
    start = match.start()
    # Find end of function (next line at same or lower indent, not empty/comment)
    rest = content[match.end():]
    lines = rest.split("\n")
    end_offset = match.end() - start
    for i, line in enumerate(lines):
        stripped = line.rstrip()
        if stripped and not stripped.startswith("#") and not stripped.startswith('"""'):
            line_indent = len(line) - len(line.lstrip())
            if line_indent <= len(indent) and line_indent > 0:
                end_offset += sum(len(l) + 1 for l in lines[:i])
                break
        if i == len(lines) - 1:
            end_offset = len(content) - start

    old_block = content[start:start + end_offset]
    new_block = new_string if new_string else old_string
    if not new_block:
        return {"found": False, "result": content, "similarity": 0.0}

    new_content = content[:start] + new_block + content[start + end_offset:]
    return {"found": True, "result": new_content, "similarity": 0.85}


def _reindent(text: str, indent: int) -> str:
    """Re-indent text to the given number of spaces."""
    lines = text.split("\n")
    result = [" " * indent + lines[0].lstrip()]
    for line in lines[1:]:
        result.append(line)
    return "\n".join(result)


# ============================================================
# apply_patch
# ============================================================

def apply_patch(repo_path: Path, patch_text: str) -> dict[str, Any]:
    """Apply a unified diff patch. Tries git apply first, then difflib fallback."""
    if not patch_text.strip():
        return {"success": False, "edit_method": "patch_failed", "changed": False,
                "similarity": 0.0, "message": "Empty patch text"}

    # Try git apply
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".patch", delete=False, encoding="utf-8") as tmp:
            tmp.write(patch_text)
            tmp_path = tmp.name

        result = subprocess.run(
            ["git", "apply", "--verbose", tmp_path],
            cwd=str(repo_path), capture_output=True, text=True, timeout=30,
        )
        Path(tmp_path).unlink(missing_ok=True)

        if result.returncode == 0:
            changed_files = _get_changed_files_from_patch(patch_text)
            return {"success": True, "edit_method": "patch_git_apply", "changed": True,
                    "similarity": 1.0, "message": f"git apply succeeded",
                    "changed_files": changed_files}
        else:
            stderr = result.stderr[:300] if result.stderr else "unknown error"
    except Exception as e:
        stderr = str(e)[:300]

    # Try difflib-based fallback
    try:
        d_result = _apply_patch_difflib(repo_path, patch_text)
        if d_result["found"]:
            return {"success": True, "edit_method": "patch_difflib", "changed": True,
                    "similarity": d_result.get("similarity", 0.8),
                    "message": f"difflib patch applied", "changed_files": d_result.get("changed_files", [])}
    except Exception:
        pass

    return {"success": False, "edit_method": "patch_failed", "changed": False,
            "similarity": 0.0, "message": f"Patch apply failed: {stderr[:200]}"}


def _apply_patch_difflib(repo_path: Path, patch_text: str) -> dict[str, Any]:
    """Simple difflib-based patch application for single-file patches."""
    changed_files = []
    current_file = None
    old_lines: list[str] = []
    new_lines: list[str] = []
    in_hunk = False

    for line in patch_text.split("\n"):
        if line.startswith("--- ") and not line.startswith("--- a/"):
            pass
        elif line.startswith("+++ ") and not line.startswith("+++ b/"):
            pass
        elif line.startswith("diff --git "):
            # Process previous file
            if current_file and old_lines:
                _write_patched_file(repo_path, current_file, old_lines, new_lines)
                changed_files.append(current_file)
            # Extract filename from +++ b/path
            parts = line.split(" ")
            if len(parts) >= 4:
                current_file = parts[3][2:]  # remove b/ prefix
            old_lines = []
            new_lines = []
            in_hunk = True
        elif in_hunk and current_file:
            if line.startswith("@@"):
                pass
            elif line.startswith("-"):
                old_lines.append(line[1:])
            elif line.startswith("+"):
                new_lines.append(line[1:])
            else:
                old_lines.append(line[1:] if line.startswith(" ") else line)
                new_lines.append(line[1:] if line.startswith(" ") else line)

    if current_file and old_lines:
        _write_patched_file(repo_path, current_file, old_lines, new_lines)
        changed_files.append(current_file)

    return {"found": len(changed_files) > 0, "similarity": 0.7, "changed_files": changed_files}


def _write_patched_file(repo_path: Path, file_path: str, old_lines: list[str], new_lines: list[str]) -> None:
    """Write patched content by replacing old_lines with new_lines in file."""
    full_path = (repo_path / file_path)
    if not full_path.exists():
        # Create new file
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text("\n".join(new_lines), encoding="utf-8")
        return

    content = full_path.read_text(encoding="utf-8")
    old_text = "\n".join(old_lines)
    new_text = "\n".join(new_lines)
    if old_text in content:
        full_path.write_text(content.replace(old_text, new_text, 1), encoding="utf-8")
    elif old_lines:
        # Fuzzy match
        match = _line_window_fuzzy_match(content, old_text, new_text)
        if match["found"]:
            full_path.write_text(match["result"], encoding="utf-8")


def _get_changed_files_from_patch(patch_text: str) -> list[str]:
    """Extract changed filenames from patch text."""
    files = set()
    for line in patch_text.split("\n"):
        if line.startswith("diff --git "):
            parts = line.split(" ")
            if len(parts) >= 4:
                files.add(parts[3][2:])  # remove b/ prefix
    return list(files)
