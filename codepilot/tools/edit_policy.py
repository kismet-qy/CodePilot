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
        # string normalization / slug indicators
        "slug", "slugify", "separator", "whitespace",
        "strip", "normalize", "leading", "trailing",
        "dash", "hyphen", "duplicate", "repeated",
        # algorithm boundary indicators
        "hamming", "levenshtein", "distance metric",
        "unequal length", "different length", "extra character",
        "empty string", "boundary", "edge case",
        "incorrectly returns", "ignoring extra",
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


@dataclass
class TargetFunctionResult:
    """Result of target function inference with confidence and signals."""
    function_name: str | None = None
    confidence: float = 0.0
    signals: list[str] = field(default_factory=list)
    candidates: list[dict] = field(default_factory=list)


def infer_target_function(
    task_prompt: str,
    file_path: str = "",
    test_failure_summary: str = "",
    skill_name: str = "",
    source_code: str = "",
    test_code: str = "",
) -> TargetFunctionResult:
    """Infer target function using multi-signal ranking. v0.2.5"""
    result = TargetFunctionResult()
    combined = f"{task_prompt} {test_failure_summary} {skill_name}".lower()

    # Helper / CLI penalty: functions that are likely helpers, not public API
    _HELPER_PENALTY = {
        "smart_truncate", "helper", "normalize", "sanitize",
        "utils", "_internal", "_parse", "_validate", "_normalize",
        "truncate", "split", "join", "replace",
    }
    _CLI_HELPER_PENALTY = {
        "parse_args", "main", "cli", "slugify_params",
        "setup", "init", "run",
    }

    # --- Extract all function names from source ---
    import ast as _ast
    source_funcs: list[str] = []
    source_classes: list[str] = []
    if source_code:
        try:
            tree = _ast.parse(source_code)
            for node in _ast.walk(tree):
                if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                    source_funcs.append(node.name)
                elif isinstance(node, _ast.ClassDef):
                    source_classes.append(node.name)
                    # Add class name as candidate for target inference
                    source_funcs.append(node.name)
        except SyntaxError:
            pass
    elif file_path:
        try:
            p = Path(file_path)
            if p.exists() and p.suffix == ".py":
                tree = _ast.parse(p.read_text(encoding="utf-8"))
                for node in _ast.walk(tree):
                    if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                        source_funcs.append(node.name)
        except Exception:
            pass

    # --- Fallback 0: Known function name patterns from built-in skills (weight 4) ---
    # Used when source AST is unavailable but task context strongly matches a known pattern.
    _KNOWN_PATTERNS = {
        "parse_user": ["parse_user", "json_parser", "keyerror"],
        "get_timeout": ["get_timeout", "timeout", "config"],
        "is_palindrome": ["is_palindrome", "palindrome", "string_utils"],
        "paginate": ["paginate", "pagination", "offset"],
        "calculate_total": ["calculate_total", "order_total", "discount"],
        "fetch_user_name": ["fetch_user_name", "async", "await"],
        "divide": ["divide", "calculator"],
    }
    if not source_funcs:
        pattern_scores = {}
        for func_name, keywords in _KNOWN_PATTERNS.items():
            score = sum(1 for kw in keywords if kw in combined)
            if score > 0:
                pattern_scores[func_name] = score
        if pattern_scores:
            result.function_name = max(pattern_scores, key=pattern_scores.get)
            result.confidence = 0.5
            result.signals.append("known_pattern_fallback")
            return result
        return result

    # --- Signal 1: Explicit function name in task prompt (weight 5) ---
    # Direct mention like "slugify function" or "parse_user has a bug"
    import re
    task_lower = task_prompt.lower()
    for fn in source_funcs:
        fn_lower = fn.lower()
        if re.search(rf'\b{re.escape(fn_lower)}\b', task_lower):
            result.candidates.append({"name": fn, "score": 5, "signal": "explicit_in_task"})
            result.signals.append(f"explicit_in_task: {fn}")

    # --- Signal 2: Test code function calls (weight 5-7) ---
    if test_code:
        test_calls = _extract_called_functions_from_tests(test_code)
        test_imports = _extract_imported_functions_from_tests(test_code)
        for fn in source_funcs:
            in_calls = fn in test_calls
            in_imports = fn in test_imports
            if in_calls and in_imports:
                # Imported AND called: strongest test signal
                result.candidates.append({"name": fn, "score": 7, "signal": "imported_and_called_in_test"})
                result.signals.append(f"imported_and_called_in_test: {fn}")
            elif in_calls:
                result.candidates.append({"name": fn, "score": 5, "signal": "called_in_test"})
                result.signals.append(f"called_in_test: {fn}")
            elif in_imports:
                result.candidates.append({"name": fn, "score": 3, "signal": "imported_in_test_only"})
                result.signals.append(f"imported_in_test_only: {fn}")

    # --- Signal 3: Failure summary mentions function (weight 4) ---
    if test_failure_summary:
        fail_lower = test_failure_summary.lower()
        for fn in source_funcs:
            if fn.lower() in fail_lower:
                result.candidates.append({"name": fn, "score": 4, "signal": "in_failure_traceback"})
                result.signals.append(f"in_failure_traceback: {fn}")

    # --- Signal 4: File/package name match (weight 3) ---
    if file_path:
        fname = Path(file_path).stem.lower()
        for fn in source_funcs:
            fn_lower = fn.lower()
            # Exact match with file stem, or file stem is a substring of function name
            if fn_lower == fname or fname in fn_lower.replace("_", ""):
                result.candidates.append({"name": fn, "score": 3, "signal": "file_name_match"})
                result.signals.append(f"file_name_match: {fn} ↔ {fname}")

    # --- Signal 5: Keyword overlap with task (weight 2) ---
    # Only for non-helper functions
    for fn in source_funcs:
        if fn.lower() in _HELPER_PENALTY:
            continue
        fn_keywords = fn.lower().replace("_", " ").split()
        overlap = sum(1 for kw in fn_keywords if kw in task_lower)
        if overlap > 0:
            result.candidates.append({"name": fn, "score": 2, "signal": f"keyword_overlap:{overlap}"})

    # --- Signal 6: Skill hint (weight 1) ---
    if skill_name and "normalization" in skill_name.lower():
        # Prefer public transform/API functions over helpers
        for fn in source_funcs:
            if fn.lower() in _HELPER_PENALTY:
                continue
            if not any(c["name"] == fn for c in result.candidates):
                result.candidates.append({"name": fn, "score": 1, "signal": "skill_hint"})

    # --- Aggregation: sum scores, apply penalties, tiebreak ---
    scores: dict[str, int] = {}
    best_signal: dict[str, str] = {}

    for c in result.candidates:
        fn = c["name"]
        score = c["score"]
        signal = c.get("signal", "")
        fn_lower = fn.lower()
        # Helper penalty (unless strong direct signal)
        if fn_lower in _HELPER_PENALTY and signal not in (
            "imported_and_called_in_test", "called_in_test", "explicit_in_task"):
            score = max(0, score - 3)
        # CLI helper penalty (harsher)
        if fn_lower in _CLI_HELPER_PENALTY and signal != "imported_and_called_in_test":
            score = max(0, score - 4)
        scores[fn] = scores.get(fn, 0) + score
        prev = best_signal.get(fn, "")
        if _signal_rank(signal) > _signal_rank(prev):
            best_signal[fn] = signal

    if not scores:
        return _fallback_result(result, source_funcs, combined, _HELPER_PENALTY, _KNOWN_PATTERNS)

    max_score = max(scores.values())
    top_candidates = [fn for fn, s in scores.items() if s == max_score]

    if len(top_candidates) > 1:
        best = _apply_tiebreak(top_candidates, best_signal, source_funcs, file_path, result)
    else:
        best = top_candidates[0]

    result.function_name = best
    result.confidence = min(1.0, max_score / 10.0)
    result.candidates = sorted(
        [{"name": k, "total_score": scores[k], "best_signal": best_signal.get(k, "")}
         for k in scores],
        key=lambda x: x["total_score"], reverse=True,
    )

    return result


def _signal_rank(signal: str) -> int:
    _rank = {"imported_and_called_in_test": 7, "called_in_test": 6,
             "explicit_in_task": 5, "in_failure_traceback": 4,
             "file_name_match": 3, "keyword_overlap": 2,
             "imported_in_test_only": 1, "skill_hint": 0}
    return _rank.get(signal, 0)


def _apply_tiebreak(top, best_signal, source_funcs, file_path, result):
    # Rule a: imported_and_called_in_test
    for fn in top:
        if best_signal.get(fn) == "imported_and_called_in_test":
            result.signals.append(f"tiebreak_reason: imported_and_called_in_test for {fn}")
            return fn
    # Rule b: called_in_test
    for fn in top:
        if best_signal.get(fn) == "called_in_test":
            result.signals.append(f"tiebreak_reason: called_in_test for {fn}")
            return fn
    # Rule c: explicit_in_task
    for fn in top:
        if best_signal.get(fn) == "explicit_in_task":
            result.signals.append(f"tiebreak_reason: explicit_in_task for {fn}")
            return fn
    # Rule d: public_api_name_match
    if file_path:
        fstem = Path(file_path).stem.lower()
        for fn in top:
            if fn.lower() == fstem:
                result.signals.append(f"tiebreak_reason: public_api_name_match {fn} ↔ {fstem}")
                return fn
    # Rule g: non_helper preferred
    non_h = [fn for fn in top if not _is_helper_or_cli(fn)]
    if non_h:
        result.signals.append(f"tiebreak_reason: non_helper_over_helper ({non_h[0]})")
        return non_h[0]
    # Rule h: source order
    for fn in source_funcs:
        if fn in top:
            result.signals.append(f"tiebreak_reason: source_order for {fn}")
            return fn
    return top[0]


def _is_helper_or_cli(fn: str) -> bool:
    _h = {"smart_truncate", "helper", "normalize", "sanitize", "utils",
          "_internal", "_parse", "_validate", "_normalize", "truncate",
          "split", "join", "replace"}
    _c = {"parse_args", "main", "cli", "slugify_params", "setup", "init", "run"}
    return fn.lower() in _h or fn.lower() in _c


def _fallback_result(result, source_funcs, combined, helper_set, known_patterns):
    pattern_scores = {}
    for func_name, keywords in known_patterns.items():
        score = sum(1 for kw in keywords if kw in combined)
        if score > 0:
            pattern_scores[func_name] = score
    if pattern_scores:
        result.function_name = max(pattern_scores, key=pattern_scores.get)
        result.confidence = 0.5
        result.signals.append("known_pattern_fallback")
        return result
    for fn in source_funcs:
        if fn.lower() not in helper_set:
            result.function_name = fn
            result.confidence = 0.3
            result.signals.append("fallback_non_helper")
            return result
    return result


def _extract_called_functions_from_tests(test_source: str) -> set[str]:
    """Extract function call names from test source code using AST."""
    import ast as _ast
    calls: set[str] = set()
    try:
        tree = _ast.parse(test_source)
        for node in _ast.walk(tree):
            if isinstance(node, _ast.Call):
                if isinstance(node.func, _ast.Name):
                    calls.add(node.func.id)
                elif isinstance(node.func, _ast.Attribute):
                    # module.func() → extract func
                    calls.add(node.func.attr)
    except SyntaxError:
        pass
    return calls


def _extract_imported_functions_from_tests(test_source: str) -> set[str]:
    """Extract function names imported from modules in test source."""
    import ast as _ast
    imports: set[str] = set()
    try:
        tree = _ast.parse(test_source)
        for node in _ast.walk(tree):
            if isinstance(node, _ast.ImportFrom):
                for alias in node.names:
                    imports.add(alias.name)
    except SyntaxError:
        pass
    return imports


def rank_edit_candidate_lines(
    source_code: str,
    task_prompt: str,
    skill_name: str = "",
) -> list[dict]:
    """Rank source lines by relevance for expression-level bug editing. v0.2.5"""
    import re
    lines = source_code.split("\n")
    candidates: list[dict] = []

    # Keywords that suggest a line is relevant to the fix
    _RELEVANCE_KW = [
        "strip", "separator", "trim", "normalize", "regex",
        "replace", "DEFAULT_SEPARATOR", "re.sub",
        "DUPLICATE_DASH", "strip(", "lstrip", "rstrip",
        "cleanup", "remove redundant",
    ]

    for i, line in enumerate(lines):
        score = 0
        reasons: list[str] = []
        line_lower = line.lower().strip()
        for kw in _RELEVANCE_KW:
            if kw.lower() in line_lower:
                score += 1
                reasons.append(f"contains:{kw}")

        # Lines that are comments about cleanup/redundant are highly relevant
        if "#" in line and any(k in line_lower for k in ("redundant", "cleanup", "strip", "separator")):
            score += 2
            reasons.append("cleanup_comment")

        # Lines with .sub(...) or re.sub are very relevant (regex replacement)
        if re.search(r'(?:re\.)?sub\(', line):
            score += 2
            reasons.append("regex_substitution")

        if score > 0:
            candidates.append({
                "line_number": i + 1,
                "line_text": line.strip()[:150],
                "score": score,
                "reasons": reasons,
            })

    return sorted(candidates, key=lambda c: c["score"], reverse=True)
