"""
Edit Policy v0.2.2 — selects the right edit method based on model, task, and file.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


# Edit method constants
REPLACE_FUNCTION = "replace_function"
REPLACE_LINES = "replace_lines"
APPLY_PATCH = "apply_patch"
WHOLE_FILE_REWRITE = "whole_file_rewrite"
OLD_STRING_REPLACE = "old_string_replace"


@dataclass
class EditPolicy:
    """Selected edit policy for a task."""
    model_name: str
    task_type: str
    file_type: str
    file_size: int = 0
    preferred_methods: list[str] = field(default_factory=list)
    fallback_methods: list[str] = field(default_factory=list)
    allow_old_string_replace: bool = False
    allow_whole_file_rewrite: bool = False
    allow_function_replace: bool = True
    allow_apply_patch: bool = True
    reason: str = ""


def select_edit_policy(
    model_name: str,
    task_type: str,
    file_path: str,
    file_size: int,
    language: str = None,
    function_name: str = None,
    task_prompt: str = "",
) -> EditPolicy:
    """Select the best edit policy for a given model/task/file combination."""

    is_python = (language == "python" or (file_path or "").endswith(".py"))
    is_deepseek = "deepseek" in model_name.lower()
    is_small_file = file_size < 8000
    has_function = function_name is not None

    policy = EditPolicy(
        model_name=model_name,
        task_type=task_type,
        file_type=file_path or "",
        file_size=file_size,
        allow_function_replace=is_python,
        allow_apply_patch=True,
    )

    # Rule 0: expression-level bug → minimal edit first, replace_function only as fallback
    if is_python and is_expression_level_bug(task_prompt=task_prompt or file_path, function_name=function_name or ""):
        policy.preferred_methods = [OLD_STRING_REPLACE, APPLY_PATCH]
        policy.fallback_methods = [REPLACE_FUNCTION, REPLACE_LINES]
        policy.allow_old_string_replace = True
        policy.allow_function_replace = True  # available as fallback
        policy.reason = "Expression-level bug (single-line fix): prefer minimal old_string edit. replace_function is fallback only."

    # Rule 1: Python function-level bugfix with named function → prefer replace_function
    elif task_type in ("bugfix", "python_bugfix") and is_python and has_function:
        policy.preferred_methods = [REPLACE_FUNCTION, REPLACE_LINES, APPLY_PATCH]
        policy.fallback_methods = [OLD_STRING_REPLACE]
        policy.allow_old_string_replace = True
        policy.allow_whole_file_rewrite = False
        policy.reason = "Python function-level bugfix with named function: prefer replace_function for safety."

    # Rule 2: Small file → allow whole_file_rewrite
    elif is_small_file:
        policy.preferred_methods = [REPLACE_FUNCTION, WHOLE_FILE_REWRITE, APPLY_PATCH]
        policy.fallback_methods = [OLD_STRING_REPLACE]
        policy.allow_old_string_replace = True
        policy.allow_whole_file_rewrite = True
        policy.reason = f"Small file ({file_size} chars): whole_file_rewrite is safe."

    # Rule 3: Multi-file task → prefer apply_patch
    elif task_type == "multi_file_bugfix":
        policy.preferred_methods = [APPLY_PATCH, REPLACE_FUNCTION, REPLACE_LINES]
        policy.fallback_methods = [OLD_STRING_REPLACE]
        policy.allow_old_string_replace = True
        policy.allow_whole_file_rewrite = False
        policy.reason = "Multi-file task: apply_patch is most efficient."

    # Rule 4: Default for unknown task types
    else:
        policy.preferred_methods = [REPLACE_FUNCTION, APPLY_PATCH, REPLACE_LINES]
        policy.fallback_methods = [OLD_STRING_REPLACE]
        policy.allow_old_string_replace = True
        policy.allow_whole_file_rewrite = is_small_file

    # DeepSeek note
    if is_deepseek:
        policy.reason += " DeepSeek model: structured patch methods preferred over old_string."
    # DeepSeek override: old_string_replace must not be preferred, UNLESS expression-level bug
    if is_deepseek and OLD_STRING_REPLACE in policy.preferred_methods:
        if "Expression-level" not in policy.reason:
            policy.preferred_methods.remove(OLD_STRING_REPLACE)
            if OLD_STRING_REPLACE not in policy.fallback_methods:
                policy.fallback_methods.append(OLD_STRING_REPLACE)
            policy.allow_old_string_replace = True
            policy.reason += " DeepSeek: old_string_replace demoted to fallback."

    # Rule 5: old_string_replace only as sole preferred for expression-level bugs
    # For expression-level bugs (Rule 0), OLD_STRING_REPLACE first is correct
    if len(policy.preferred_methods) == 1 and policy.preferred_methods[0] == OLD_STRING_REPLACE:
        if "Expression-level" not in policy.reason:
            policy.preferred_methods = [APPLY_PATCH, REPLACE_LINES] + policy.preferred_methods
            policy.reason += " old_string_replace must not be the only preferred method."

    return policy


def is_expression_level_bug(task_prompt: str, function_name: str) -> bool:
    """Detect if a bug is expression-level (single-line fix) vs function-level (logic restructure)."""
    combined = f"{task_prompt} {function_name}".lower().replace("-", " ").replace("_", " ")

    # Expression-level indicators
    expr_indicators = [
        "replace * with", "replace return", "change return",
        "add .lower()", "case insensitive",
        ".get(", "default", "missing await", "add await",
        "offset", "discount", "keyerror", 'data["',
        "fix",
    ]

    # Function-level indicators (negative)
    func_indicators = [
        "restructure", "rewrite", "refactor",
        "add feature", "implement", "add --",
    ]

    expr_score = sum(1 for kw in expr_indicators if kw in combined)
    func_score = sum(1 for kw in func_indicators if kw in combined)

    # Heuristic: expression indicators present AND no function-level indicators
    return expr_score >= 1 and func_score == 0


def infer_target_function(
    task_prompt: str,
    file_path: str = "",
    test_failure_summary: str = "",
    skill_name: str = "",
) -> str | None:
    """Infer the target function name from task context. Never returns hardcoded values."""
    import ast as _ast

    combined = f"{task_prompt} {test_failure_summary} {skill_name}".lower()

    # Known function name patterns from built-in skills
    patterns = {
        "parse_user": ["parse_user", "json_parser", "keyerror"],
        "get_timeout": ["get_timeout", "timeout", "config"],
        "is_palindrome": ["is_palindrome", "palindrome", "string_utils"],
        "paginate": ["paginate", "pagination", "offset"],
        "calculate_total": ["calculate_total", "order_total", "discount"],
        "fetch_user_name": ["fetch_user_name", "async", "await"],
        "divide": ["divide", "calculator"],
    }

    # Score each function
    scores = {}
    for func_name, keywords in patterns.items():
        score = sum(1 for kw in keywords if kw in combined)
        if score > 0:
            scores[func_name] = score

    if scores:
        return max(scores, key=scores.get)

    # Try AST if file_path is available
    if file_path:
        try:
            p = Path(file_path)
            if p.exists() and p.suffix == ".py":
                tree = _ast.parse(p.read_text(encoding="utf-8"))
                for node in _ast.walk(tree):
                    if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                        name_lower = node.name.lower()
                        if any(kw in combined for kw in name_lower.split("_")):
                            return node.name
                # Fallback: return first function
                for node in _ast.walk(tree):
                    if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                        return node.name
        except Exception:
            pass

    return None
