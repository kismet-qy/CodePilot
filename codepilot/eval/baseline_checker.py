"""
Baseline Checker - verifies example repos still contain their intended bugs.

Runs before each eval task to ensure the original examples/ repo has not
been accidentally fixed. If a baseline is broken, the eval task fails fast.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


# Known buggy patterns per example.
# At least ONE pattern in each list must be found for the baseline to pass.
BASELINE_CHECKS: dict[str, list[str]] = {
    "buggy_calculator": ["return a * b"],
    "buggy_string_utils": ["return s == s[::-1]"],
    "buggy_pagination": ["return items[page:page + page_size]"],
    "buggy_async": ["return _fetch_user_name_from_db(user_id)"],
    "buggy_config": ['config.get("timeout")', "config.get('timeout')"],
    "buggy_json_parser": ['data["name"]', "data['name']"],
    "buggy_order_total": ["total += line_total"],
}

# Fixed patterns that should NOT be present in buggy baseline.
# Use code-only patterns to avoid false positives from comments/docstrings.
FIXED_PATTERNS: dict[str, list[str]] = {
    "buggy_string_utils": ["return s.lower() == s[::-1].lower()"],
    "buggy_pagination": ["offset = (page - 1)"],
    "buggy_async": ["return await _fetch_user_name_from_db"],
    "buggy_config": ['config.get("timeout", 30)', "config.get('timeout', 30)"],
    "buggy_json_parser": ['data.get("name", "unknown")', "data.get('name', 'unknown')"],
    "buggy_order_total": ["discount = item.get"],
}


def check_buggy_baseline(source_repo: Path, task_id: str) -> dict[str, Any]:
    """
    Check that a source repo still contains the expected buggy baseline.

    Required patterns: at least ONE per list must be found (OR logic).
    Fixed patterns: NONE must be present.

    Returns:
        {"ok": bool, "repo": str, "checks": [...], "message": str}
    """
    repo_name = source_repo.name
    result: dict[str, Any] = {
        "ok": True,
        "repo": repo_name,
        "task_id": task_id,
        "checks": [],
        "message": "",
    }

    # Required buggy patterns — at least one per list must match
    required = BASELINE_CHECKS.get(repo_name, [])
    if required:
        any_found = any(_pattern_in_repo(source_repo, p) for p in required)
        result["checks"].append({
            "type": "required_bug",
            "patterns": required,
            "any_found": any_found,
        })
        if not any_found:
            result["ok"] = False
            result["message"] = (
                f"Baseline check FAILED: none of the expected buggy patterns "
                f"{required} found in {source_repo}. "
                f"The repo may have been accidentally fixed. "
                f"Please restore the original bug."
            )

    # Fixed patterns — NONE must be present
    fixed = FIXED_PATTERNS.get(repo_name, [])
    for pattern in fixed:
        found = _pattern_in_repo(source_repo, pattern)
        if found:
            result["ok"] = False
            result["checks"].append({
                "type": "unexpected_fix",
                "pattern": pattern,
                "found": True,
                "note": "Fixed pattern found in code — baseline is not buggy",
            })
            if not result["message"]:
                result["message"] = (
                    f"Baseline check FAILED: fixed pattern "
                    f"'{pattern}' found in {source_repo}. "
                    f"The repo appears to have been repaired already."
                )

    if result["ok"]:
        result["message"] = f"All baseline checks passed for {repo_name}"

    return result


def _pattern_in_repo(repo_path: Path, pattern: str) -> bool:
    """Check if a string pattern exists in any .py file in the repo (code only, no comments)."""
    for py_file in repo_path.glob("**/*.py"):
        try:
            content = py_file.read_text(encoding="utf-8")
            # Strip comment lines to avoid false positives from docstrings
            code_lines = [
                line for line in content.split("\n")
                if not line.strip().startswith("#")
            ]
            code_only = "\n".join(code_lines)
            if pattern in code_only:
                return True
        except Exception:
            pass
    return False
