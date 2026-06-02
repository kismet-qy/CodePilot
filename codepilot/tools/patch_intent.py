"""
Patch Intent Engine v0.2.1 — high-level code modification without exact old_string.

LLM expresses intent; tool layer does the precise file manipulation.
"""

from __future__ import annotations

import ast
import difflib
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class PatchIntent:
    """LLM-expressed modification intent."""
    operation: str = ""  # replace_function | replace_lines | apply_unified_diff | whole_file_rewrite | old_string_replace
    path: str = ""
    function_name: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    new_code: Optional[str] = None
    patch_text: Optional[str] = None
    old_string: Optional[str] = None
    new_string: Optional[str] = None
    reason: Optional[str] = None


@dataclass
class PatchResult:
    """Result of applying a patch intent."""
    success: bool = False
    operation: str = ""
    changed: bool = False
    changed_files: list[str] = field(default_factory=list)
    message: str = ""
    fallback_used: bool = False
    error: Optional[str] = None


def apply_patch_intent(repo_path: Path, intent: PatchIntent) -> PatchResult:
    """Apply a PatchIntent to the repository. Dispatches to the right tool."""
    op = intent.operation

    if op == "replace_function" and intent.function_name:
        return _do_replace_function(repo_path, intent)
    elif op == "replace_lines" and intent.start_line:
        return _do_replace_lines(repo_path, intent)
    elif op == "apply_unified_diff" and intent.patch_text:
        return _do_apply_patch(repo_path, intent)
    elif op == "old_string_replace" and intent.old_string and intent.new_string:
        return _do_old_string_fallback(repo_path, intent)
    else:
        return PatchResult(success=False, operation=op,
            message=f"Unsupported or incomplete patch intent: operation={op}")


# ============================================================
# replace_function
# ============================================================

def _do_replace_function(repo_path: Path, intent: PatchIntent) -> PatchResult:
    """Replace a Python function body using AST parsing."""
    full_path = _resolve_path(repo_path, intent.path)
    if not full_path:
        return PatchResult(success=False, operation="replace_function",
            message=f"Path not found: {intent.path}")

    if not full_path.suffix == ".py":
        return PatchResult(success=False, operation="replace_function",
            message=f"Unsupported file type: {full_path.suffix}. Only .py files supported.")

    try:
        source = full_path.read_text(encoding="utf-8")
    except Exception as e:
        return PatchResult(success=False, operation="replace_function",
            message=f"Error reading file: {e}", error=str(e))

    # Backup for rollback
    backup = source

    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return PatchResult(success=False, operation="replace_function",
            message=f"Source file has syntax error, cannot parse: {e}", error=str(e))

    # Find the function node
    target_node = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == intent.function_name:
                target_node = node
                break

    if target_node is None:
        return PatchResult(success=False, operation="replace_function",
            message=f"Function '{intent.function_name}' not found in {intent.path}")

    # Get start/end lines and function type
    start_line = target_node.lineno
    end_line = target_node.end_lineno or start_line
    orig_func_type = "async def" if isinstance(target_node, ast.AsyncFunctionDef) else "def"

    if not intent.new_code:
        return PatchResult(success=False, operation="replace_function",
            message="No new_code provided for replace_function")

    # Guard: new_code must contain the function definition
    if not intent.new_code.strip().startswith(("def ", "async def ")):
        return PatchResult(success=False, operation="replace_function",
            message=f"function_signature_missing: new_code does not start with 'def' or 'async def'.",
            error="function_signature_missing")

    # Build new source
    lines = source.split("\n")
    new_lines = lines[:start_line - 1] + intent.new_code.split("\n") + lines[end_line:]
    new_source = "\n".join(new_lines)

    # Validate replacement: syntax + function preservation + type match + name match
    validation = validate_replacement_function(
        original_source=source,
        new_source=new_source,
        function_name=intent.function_name,
        original_func_type=orig_func_type,
    )

    if not validation["valid"]:
        return PatchResult(success=False, operation="replace_function",
            message=f"{validation['error']}. File rolled back.",
            error=validation["error"])

    # Write
    try:
        full_path.write_text(new_source, encoding="utf-8")
    except Exception as e:
        full_path.write_text(backup, encoding="utf-8")
        return PatchResult(success=False, operation="replace_function",
            message=f"Error writing file: {e}", error=str(e))

    return PatchResult(success=True, operation="replace_function", changed=True,
        changed_files=[intent.path],
        message=f"Replaced function '{intent.function_name}' in {intent.path} "
                f"(lines {start_line}-{end_line}), signature preserved")


# ============================================================
# replace_function validation
# ============================================================

def validate_replacement_function(
    original_source: str,
    new_source: str,
    function_name: str,
    original_func_type: str = "def",
) -> dict:
    """Validate that a function replacement preserves signature, critical calls, and return keys."""
    result = {
        "valid": True, "error": None,
        "original_function_type": "", "new_function_type": "",
        "function_preserved": False,
        "signature_preserved": False, "args_preserved": False,
        "critical_calls_preserved": True, "return_keys_preserved": True,
    }

    # Parse both
    try:
        orig_tree = ast.parse(original_source)
    except SyntaxError:
        result["valid"] = False
        result["error"] = "syntax_check_failed: original source has syntax error"
        return result

    try:
        new_tree = ast.parse(new_source)
    except SyntaxError as e:
        result["valid"] = False
        result["error"] = f"syntax_check_failed: {e}"
        return result

    # Find function in both
    orig_node = _find_func(orig_tree, function_name)
    if orig_node is None:
        result["valid"] = False
        result["error"] = f"function_not_found: '{function_name}' not in original source"
        return result

    result["original_function_type"] = "async def" if isinstance(orig_node, ast.AsyncFunctionDef) else "def"

    new_node = _find_func(new_tree, function_name)
    if new_node is None:
        result["valid"] = False
        result["error"] = f"function_signature_missing: '{function_name}' was removed by replacement"
        return result

    result["new_function_type"] = "async def" if isinstance(new_node, ast.AsyncFunctionDef) else "def"
    result["function_preserved"] = True

    # Type match
    if result["original_function_type"] != result["new_function_type"]:
        result["valid"] = False
        result["error"] = f"function_type_mismatch: original '{result['original_function_type']}', new '{result['new_function_type']}'"
        return result

    # Name match
    if new_node.name != function_name:
        result["valid"] = False
        result["error"] = f"function_name_mismatch: expected '{function_name}', got '{new_node.name}'"
        return result

    # ---- Signature validation ----
    orig_sig = extract_function_signature(original_source, function_name)
    new_sig = extract_function_signature(new_source, function_name)

    if orig_sig["arg_count"] != new_sig["arg_count"]:
        result["valid"] = False
        result["error"] = f"function_args_changed: arg count {orig_sig['arg_count']} → {new_sig['arg_count']}"
        return result

    if orig_sig["args"] != new_sig["args"]:
        result["valid"] = False
        result["error"] = (
            f"function_signature_changed: args changed from {orig_sig['args']} to {new_sig['args']}"
        )
        return result

    result["signature_preserved"] = True
    result["args_preserved"] = True

    # ---- Critical calls validation ----
    orig_calls = extract_function_calls(original_source, function_name)
    new_calls = extract_function_calls(new_source, function_name)

    # General: calls that exist in original must exist in new
    removed_calls = orig_calls - new_calls
    # Filter for common library calls that are semantically important
    critical_removed = {c for c in removed_calls if _is_critical_call(c, orig_calls)}
    if critical_removed:
        result["valid"] = False
        result["critical_calls_preserved"] = False
        result["error"] = f"critical_call_removed: {', '.join(sorted(critical_removed))}"
        return result

    result["critical_calls_preserved"] = True

    # ---- Return keys validation ----
    orig_keys = extract_return_dict_keys(original_source, function_name)
    new_keys = extract_return_dict_keys(new_source, function_name)

    if orig_keys and new_keys:
        removed_keys = orig_keys - new_keys
        if removed_keys:
            result["valid"] = False
            result["return_keys_preserved"] = False
            result["error"] = f"return_keys_removed: {', '.join(sorted(removed_keys))}"
            return result

    result["return_keys_preserved"] = True

    return result


def _find_func(tree, name):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    return None


def extract_function_signature(source: str, function_name: str) -> dict:
    """Extract function argument names and return annotation."""
    tree = ast.parse(source)
    node = _find_func(tree, function_name)
    if node is None:
        return {"name": function_name, "is_async": False, "args": [], "arg_count": 0, "returns": ""}
    args = [a.arg for a in node.args.args]
    returns = ""
    if node.returns:
        try:
            returns = ast.unparse(node.returns)
        except Exception:
            returns = str(node.returns)
    return {
        "name": node.name,
        "is_async": isinstance(node, ast.AsyncFunctionDef),
        "args": args,
        "arg_count": len(args),
        "returns": returns,
    }


def extract_function_calls(source: str, function_name: str) -> set[str]:
    """Extract all function call names within a target function."""
    tree = ast.parse(source)
    node = _find_func(tree, function_name)
    if node is None:
        return set()

    calls = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            if isinstance(child.func, ast.Name):
                calls.add(child.func.id)
            elif isinstance(child.func, ast.Attribute):
                # e.g., data.get → "data.get"
                parts = []
                obj = child.func
                while isinstance(obj, ast.Attribute):
                    parts.append(obj.attr)
                    obj = obj.value
                if isinstance(obj, ast.Name):
                    parts.append(obj.id)
                calls.add(".".join(reversed(parts)))
    return calls


def extract_return_dict_keys(source: str, function_name: str) -> set[str]:
    """Extract string literal keys from return dict literals in a function."""
    tree = ast.parse(source)
    node = _find_func(tree, function_name)
    if node is None:
        return set()

    keys = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Return) and child.value:
            if isinstance(child.value, ast.Dict):
                for k in child.value.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str):
                        keys.add(k.value)
    return keys


def _is_critical_call(call_name: str, all_orig_calls: set[str]) -> bool:
    """Heuristic: calls that are semantically load-bearing."""
    critical_patterns = ["loads", "dumps", "open", "get", "await", "len", "range", "read", "write"]
    return any(p in call_name.lower() for p in critical_patterns)


# ============================================================
# replace_lines
# ============================================================

def _do_replace_lines(repo_path: Path, intent: PatchIntent) -> PatchResult:
    """Replace specific line range in a file."""
    full_path = _resolve_path(repo_path, intent.path)
    if not full_path:
        return PatchResult(success=False, operation="replace_lines",
            message=f"Path not found: {intent.path}")

    try:
        source = full_path.read_text(encoding="utf-8")
    except Exception as e:
        return PatchResult(success=False, operation="replace_lines",
            message=f"Error reading file: {e}", error=str(e))

    lines = source.split("\n")
    total_lines = len(lines)

    start = max(1, intent.start_line or 1)
    end = min(total_lines, intent.end_line or start)

    if start > total_lines or end < 1 or start > end:
        return PatchResult(success=False, operation="replace_lines",
            message=f"Invalid line range: {start}-{end} (file has {total_lines} lines)")

    if not intent.new_code:
        return PatchResult(success=False, operation="replace_lines",
            message="No new_code provided for replace_lines")

    # Build new content
    new_lines = lines[:start - 1] + intent.new_code.split("\n") + lines[end:]
    new_source = "\n".join(new_lines)

    # Syntax check for .py files
    if full_path.suffix == ".py":
        try:
            ast.parse(new_source)
        except SyntaxError as e:
            return PatchResult(success=False, operation="replace_lines",
                message=f"New code has syntax error: {e}", error=str(e))

    try:
        full_path.write_text(new_source, encoding="utf-8")
    except Exception as e:
        return PatchResult(success=False, operation="replace_lines",
            message=f"Error writing file: {e}", error=str(e))

    return PatchResult(success=True, operation="replace_lines", changed=True,
        changed_files=[intent.path],
        message=f"Replaced lines {start}-{end} in {intent.path}")


# ============================================================
# apply_patch
# ============================================================

def _do_apply_patch(repo_path: Path, intent: PatchIntent) -> PatchResult:
    """Apply a unified diff patch."""
    if not intent.patch_text:
        return PatchResult(success=False, operation="apply_unified_diff",
            message="No patch_text provided")

    # Try git apply
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".patch", delete=False, encoding="utf-8") as tmp:
            tmp.write(intent.patch_text)
            tmp_path = tmp.name
        result = subprocess.run(
            ["git", "apply", "--verbose", tmp_path], cwd=str(repo_path),
            capture_output=True, text=True, timeout=30,
        )
        Path(tmp_path).unlink(missing_ok=True)
        if result.returncode == 0:
            changed = _get_changed_files(intent.patch_text)
            return PatchResult(success=True, operation="apply_unified_diff",
                changed=True, changed_files=changed,
                message="git apply succeeded")
        stderr = result.stderr[:300] if result.stderr else "unknown error"
    except Exception as e:
        stderr = str(e)[:300]

    # Fallback: difflib
    try:
        changed = _difflib_patch(repo_path, intent.patch_text)
        if changed:
            return PatchResult(success=True, operation="apply_unified_diff",
                changed=True, changed_files=changed, fallback_used=True,
                message=f"difflib fallback applied")
    except Exception:
        pass

    return PatchResult(success=False, operation="apply_unified_diff",
        message=f"Patch apply failed: {stderr}")


# ============================================================
# old_string fallback
# ============================================================

def _do_old_string_fallback(repo_path: Path, intent: PatchIntent) -> PatchResult:
    """Fallback: exact old_string replacement using robust edit."""
    from .edit_tools import robust_edit_file
    result = robust_edit_file(
        repo_path=repo_path, file_path=intent.path,
        old_string=intent.old_string or "", new_string=intent.new_string or "",
        allow_fuzzy=False,
    )
    if result["success"]:
        return PatchResult(success=True, operation="old_string_replace",
            changed=True, changed_files=[intent.path],
            message=f"[{result['edit_method']}] {result['message']}")
    return PatchResult(success=False, operation="old_string_replace",
        message=result["message"], error=result["message"])


# ============================================================
# v0.2.5: Edit Application Fallback
# ============================================================

def build_replace_lines_from_failed_old_string(
    source_code: str,
    old_string: str,
    new_string: str,
    line_candidates: list[dict],
    task_prompt: str = "",
    skill_name: str = "",
) -> PatchIntent | None:
    """When old_string_replace fails, try to convert to replace_lines."""
    lines = source_code.split("\n")
    if not line_candidates or not new_string:
        return None

    # Find the best candidate line with old_string similarity
    best_candidate = None
    best_similarity = 0.0
    _RELEVANCE_KW = {"strip", "separator", "trim", "normalize", "regex",
                      "replace", "DEFAULT", "re.sub", "cleanup"}

    for lc in line_candidates[:10]:
        line_num = lc.get("line_number", 0)
        if 1 <= line_num <= len(lines):
            actual = lines[line_num - 1]
            # Check if old_string appears anywhere in or near this line
            if old_string and old_string.strip() in actual:
                best_candidate = lc
                break
            # Check keyword relevance
            score = sum(1 for kw in _RELEVANCE_KW if kw.lower() in actual.lower())
            if score > best_similarity:
                best_similarity = score
                best_candidate = lc

    if not best_candidate:
        return None

    line_num = best_candidate.get("line_number", 0)
    if line_num < 1 or line_num > len(lines):
        return None

    # Build 1-3 line replacement
    start = line_num
    end = min(line_num + 1, len(lines))  # default 1-2 lines

    # If next lines are closely related, expand range
    context = " ".join(lines[max(0, start - 1):min(len(lines), end + 1)]).lower()
    if any(kw in context for kw in ("re.sub", "duplicate_dash", "cleanup")):
        end = min(line_num + 2, len(lines))

    if end - start + 1 > 3:
        return None  # safety: max 3 lines

    new_lines = lines[:start - 1] + new_string.split("\n") + lines[end:]
    new_source = "\n".join(new_lines)

    # Syntax check
    try:
        ast.parse(new_source)
    except SyntaxError:
        return None

    return PatchIntent(
        operation="replace_lines",
        path="",
        start_line=start,
        end_line=end,
        new_code=new_string,
        reason=f"Fallback from failed old_string_replace: replaced lines {start}-{end}",
    )


def build_apply_patch_from_candidate_lines(
    source_code: str,
    target_file: str = "",
    line_candidates: list[dict] = None,
    task_prompt: str = "",
    skill_name: str = "",
) -> PatchIntent | None:
    """Try to generate an apply_patch PatchIntent from candidate lines."""
    if not line_candidates or not source_code:
        return None

    lines = source_code.split("\n")
    top = line_candidates[0] if line_candidates else None
    if not top:
        return None

    line_num = top.get("line_number", 0)
    if line_num < 1 or line_num > len(lines):
        return None

    actual_line = lines[line_num - 1]
    # Build a simple unified diff around the candidate
    context_start = max(0, line_num - 2)
    context_end = min(len(lines), line_num + 2)
    old_lines = lines[context_start:context_end]
    new_lines_placeholder = old_lines[:]

    # Mark candidate line with a hint for replacement
    if line_num - 1 - context_start < len(new_lines_placeholder):
        new_lines_placeholder[line_num - 1 - context_start] = (
            f"{actual_line}  # EDIT CANDIDATE: {top.get('reasons', [''])[0] if top.get('reasons') else 'fix needed'}"
        )

    patch_text = f"--- a/{target_file or 'source.py'}\n+++ b/{target_file or 'source.py'}\n"
    patch_text += f"@@ -{context_start + 1},{len(old_lines)} +{context_start + 1},{len(new_lines_placeholder)} @@\n"
    for ol in old_lines:
        patch_text += f" {ol}\n"

    return PatchIntent(
        operation="apply_patch",
        path=target_file or "",
        patch_text=patch_text,
        reason="Fallback from failed old_string_replace: candidate line patch",
    )


# ============================================================
# Helpers
# ============================================================

def _resolve_path(repo_path: Path, file_path: str) -> Optional[Path]:
    """Resolve file path relative to repo, safety-checked."""
    if not file_path:
        return None
    full = (repo_path / file_path).resolve()
    try:
        full.relative_to(repo_path.resolve())
    except ValueError:
        return None
    if not full.exists():
        return None
    return full


def _get_changed_files(patch_text: str) -> list[str]:
    files = set()
    for line in patch_text.split("\n"):
        if line.startswith("diff --git "):
            parts = line.split(" ")
            if len(parts) >= 4:
                files.add(parts[3][2:])
    return list(files)


def _difflib_patch(repo_path: Path, patch_text: str) -> list[str]:
    """Simple difflib-based single-file patching."""
    changed = []
    current_file = None
    old_lines: list[str] = []
    new_lines: list[str] = []

    for line in patch_text.split("\n"):
        if line.startswith("diff --git "):
            if current_file and old_lines:
                _write_patch(repo_path, current_file, old_lines, new_lines)
                changed.append(current_file)
            parts = line.split(" ")
            if len(parts) >= 4:
                current_file = parts[3][2:]
            old_lines, new_lines = [], []
        elif current_file:
            if line.startswith("--- ") or line.startswith("+++ ") or line.startswith("@@"):
                pass
            elif line.startswith("-"):
                old_lines.append(line[1:])
            elif line.startswith("+"):
                new_lines.append(line[1:])
            else:
                old_lines.append(line[1:] if line.startswith(" ") else line)
                new_lines.append(line[1:] if line.startswith(" ") else line)

    if current_file and old_lines:
        _write_patch(repo_path, current_file, old_lines, new_lines)
        changed.append(current_file)
    return changed


def _write_patch(repo_path: Path, file_path: str, old_lines: list[str], new_lines: list[str]) -> None:
    full = repo_path / file_path
    if not full.exists():
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("\n".join(new_lines), encoding="utf-8")
        return
    content = full.read_text(encoding="utf-8")
    old_text = "\n".join(old_lines)
    new_text = "\n".join(new_lines)
    if old_text in content:
        full.write_text(content.replace(old_text, new_text, 1), encoding="utf-8")


def parse_patch_intent_from_llm(content: str) -> Optional[PatchIntent]:
    """Parse PatchIntent from LLM JSON response."""
    import json
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        # Try to extract JSON from markdown
        if "```json" in content:
            block = content.split("```json")[1].split("```")[0]
            try:
                data = json.loads(block)
            except json.JSONDecodeError:
                return None
        elif "{" in content:
            start = content.index("{")
            end = content.rindex("}") + 1
            try:
                data = json.loads(content[start:end])
            except json.JSONDecodeError:
                return None
        else:
            return None

    return PatchIntent(
        operation=data.get("operation", data.get("tool", "")),
        path=data.get("path", data.get("file_path", "")),
        function_name=data.get("function_name"),
        start_line=data.get("start_line"),
        end_line=data.get("end_line"),
        new_code=data.get("new_code", data.get("new_function_code")),
        patch_text=data.get("patch_text"),
        old_string=data.get("old_string"),
        new_string=data.get("new_string"),
        reason=data.get("reason"),
    )
