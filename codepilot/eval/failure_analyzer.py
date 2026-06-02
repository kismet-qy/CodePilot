"""
FailureAnalyzer v0.2.1 — categorizes task failures from trace and report data.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def analyze_failure(run_dir: Path, task_result: Any = None) -> dict[str, Any]:
    """Analyze a failed task run directory to categorize the failure. Returns structured analysis."""
    analysis = {
        "failure_category": "unknown",
        "failure_reason": "",
        "skill_mismatch": False,
        "file_path_resolution_failure": False,
        "no_tool_call": False,
        "dependency_directory_pollution": False,
        "target_function_inference_wrong_function": False,
        "llm_no_tool_call_in_react_loop": False,
        "action_bridge_fallback_triggered": False,
        "action_bridge_fallback_succeeded": False,
        "action_bridge_fallback_failed": False,
        "action_bridge_fallback_no_patch": False,
        "action_bridge_fallback_not_triggered": False,
        "semantic_repair_test_status_missing": False,
        "semantic_repair_not_triggered": False,
        "evidence": [],
        "edit_attempted_but_no_diff": False,
        "robust_edit_method_used": False,
        "edit_methods_seen": [],
    }

    trace_file = run_dir / "trace.jsonl"
    diff_file = run_dir / "diff.patch"
    test_report = run_dir / "test_report.md"

    # Check trace for edit activity
    edit_attempts = 0
    patch_attempts = 0
    edit_failures = 0
    llm_errors = 0

    if trace_file.exists():
        try:
            for line in trace_file.read_text(encoding="utf-8").strip().split("\n"):
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue

                et = event.get("event_type", "")
                tool = event.get("tool_name", "")
                success = event.get("success", True)

                if tool in ("edit_file",):
                    edit_attempts += 1
                    if not success:
                        edit_failures += 1

                if tool in ("apply_patch",) and et in ("react_action", "tool_call"):
                    patch_attempts += 1

                if et in ("edit_failed",):
                    edit_failures += 1
                    msg = event.get("message", "")[:200]
                    if msg:
                        analysis["evidence"].append(f"edit_failed: {msg}")

                if et in ("robust_edit_method_used",):
                    analysis["robust_edit_method_used"] = True
                    method = event.get("edit_method", "")
                    if method not in analysis["edit_methods_seen"]:
                        analysis["edit_methods_seen"].append(method)

                if et in ("edit_grounding_read",):
                    analysis["edit_grounding_reads"] = analysis.get("edit_grounding_reads", 0) + 1

                if et in ("edit_rewind_started",):
                    analysis["edit_rewind_count"] = analysis.get("edit_rewind_count", 0) + 1

                if et in ("edit_retry_attempted",):
                    analysis["edit_retry_attempts"] = analysis.get("edit_retry_attempts", 0) + 1

                if et in ("edit_retry_succeeded",):
                    analysis["edit_retry_successes"] = analysis.get("edit_retry_successes", 0) + 1

                if et in ("edit_retry_failed",):
                    analysis["retry_failures"] = analysis.get("retry_failures", 0) + 1
                    if analysis["retry_failures"] <= 3:
                        analysis["evidence"].append(
                            f"edit_retry_failed: {event.get('failure','')[:150] or event.get('error','')[:150]}")
                    method = event.get("edit_method", "")
                    if method not in analysis["edit_methods_seen"]:
                        analysis["edit_methods_seen"].append(method)

                if et in ("llm_error", "llm_parse_error"):
                    llm_errors += 1
                    if llm_errors <= 3:
                        analysis["evidence"].append(f"llm_error: {event.get('error', '')[:150]}")

                if et in ("patch_apply_failed",):
                    analysis["evidence"].append(f"patch_failed: {event.get('message', '')[:150]}")

                if et in ("patch_intent_generated",):
                    analysis["patch_intents_generated"] = analysis.get("patch_intents_generated", 0) + 1

                if et in ("patch_intent_applied",):
                    analysis["patch_intents_applied"] = analysis.get("patch_intents_applied", 0) + 1
                    op = event.get("operation", "")
                    if op not in analysis.setdefault("operations_used", []):
                        analysis["operations_used"].append(op)

                if et in ("patch_intent_failed",):
                    analysis["patch_intents_failed"] = analysis.get("patch_intents_failed", 0) + 1
                    analysis["evidence"].append(
                        f"patch_intent_failed: {event.get('operation','')} - {event.get('error','')[:150]}")

                # v0.2.5: detect target function inference mismatch
                if et in ("target_function_inferred",):
                    inferred = event.get("function_name", "")
                    signals = event.get("signals", [])
                    candidates = event.get("candidates", [])
                    # Check if inferred func has test evidence but is wrong
                    if inferred and candidates:
                        top_candidate = candidates[0] if candidates else {}
                        top_name = top_candidate.get("name", "")
                        # If there's a candidate with called_in_test signal but it's not the inferred one
                        has_test_signal = any("called_in_test" in s for s in signals)
                        if not has_test_signal and top_name != inferred:
                            analysis["_inferred_func"] = inferred
                            analysis["_test_func"] = top_name
                            analysis.setdefault("evidence", []).append(
                                f"target_func_inferred: {inferred} but test indicates {top_name}")
                            analysis["target_function_inference_wrong_function"] = True
        except Exception:
            pass

    # Check diff
    diff_empty = True
    if diff_file.exists():
        diff_content = diff_file.read_text(encoding="utf-8")
        if diff_content.strip() and diff_content.strip() != "# No changes detected":
            diff_empty = False

    # Check test report for function contract errors
    if test_report.exists():
        content = test_report.read_text(encoding="utf-8")
        # Detect signature/semantic changes from test failures
        if "AttributeError" in content and "'str' object has no attribute" in content:
            analysis["function_signature_changed"] = True
            analysis["evidence"].append(
                "function_signature_changed: input type mismatch — function likely receives wrong argument type")
        if "cannot import name" in content:
            analysis["function_signature_missing"] = True
            for line in content.split("\n"):
                if "cannot import name" in line:
                    analysis["evidence"].append(f"import_error: {line.strip()[:200]}")
                    break

    # Check trace for function contract validation failures
    if trace_file.exists():
        try:
            for line in trace_file.read_text(encoding="utf-8").strip().split("\n"):
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                    error = event.get("error", "") or event.get("message", "")
                    if "function_signature_changed" in error:
                        analysis["function_signature_changed"] = True
                        analysis["evidence"].append(f"signature_changed: {error[:150]}")
                    if "critical_call_removed" in error:
                        analysis["critical_call_removed"] = True
                        analysis["evidence"].append(f"critical_call_removed: {error[:150]}")
                    if "return_keys_removed" in error:
                        analysis["return_keys_removed"] = True
                        analysis["evidence"].append(f"return_keys_removed: {error[:150]}")
                except json.JSONDecodeError:
                    pass
        except Exception:
            pass

    # Check trace for replace_function validation failures
    if trace_file.exists():
        try:
            for line in trace_file.read_text(encoding="utf-8").strip().split("\n"):
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                    error = event.get("error", "") or event.get("message", "")
                    if "function_signature_missing" in error or "function_name_mismatch" in error or "function_type_mismatch" in error:
                        analysis["replace_function_validation_failures"] = analysis.get("replace_function_validation_failures", 0) + 1
                        analysis["function_signature_missing"] = True
                except json.JSONDecodeError:
                    pass
        except Exception:
            pass

    # Check test report for failure details
    test_failure_detail = ""
    if test_report.exists():
        content = test_report.read_text(encoding="utf-8")
        for line in content.split("\n"):
            if "FAILED" in line and len(line.strip()) > 20:
                test_failure_detail = line.strip()[:200]
                break

    # Categorize

    # --- v0.2.5: Detect dependency directory pollution ---
    dep_pollution = any(
        ("site-packages" in (e if isinstance(e, str) else e.get("summary", "")))
        or (".venv" in (e if isinstance(e, str) else e.get("summary", "")))
        for e in analysis.get("evidence", [])
    )
    if dep_pollution:
        analysis["dependency_directory_pollution"] = True

    # Detect file path resolution failure: read_file miss + unique candidate exists
    file_path_fail = any(
        "Did you mean" in (e if isinstance(e, str) else e.get("summary", ""))
        for e in analysis.get("evidence", [])
    )
    if file_path_fail:
        analysis["file_path_resolution_failure"] = True

    # Detect skill mismatch: skill matched but task context contradicts
    skill_matched = analysis.get("_skill_matched", "")
    task_context = analysis.get("_task_prompt", "")
    if skill_matched and task_context:
        _anti_pairs = {
            ("async_await_fix", "slug"): True,
            ("async_await_fix", "separator"): True,
            ("async_await_fix", "strip"): True,
            ("async_await_fix", "normalize"): True,
        }
        for (skill, ctx_kw), _ in _anti_pairs.items():
            if skill_matched == skill and ctx_kw in task_context.lower():
                analysis["skill_mismatch"] = True
                analysis["evidence"].append(
                    f"skill_mismatch: matched '{skill_matched}' but task contains '{ctx_kw}'")
                break

    # Detect no_tool_call: only noop actions across all rounds
    if edit_attempts == 0 and patch_attempts == 0:
        evidence_items = analysis.get("evidence", [])
        all_noop = len(evidence_items) > 0 and all(
            ("No action taken this round." in (e if isinstance(e, str) else str(e)))
            for e in evidence_items
        )
        if all_noop:
            analysis["no_tool_call"] = True

    # v0.2.5: Detect llm_no_tool_call + action bridge events from trace
    if trace_file.exists():
        try:
            all_react_actions = []
            bridge_events = set()
            for line in trace_file.read_text(encoding="utf-8").strip().split("\n"):
                if not line.strip(): continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError: continue
                et = event.get("event_type", "")
                tool = event.get("tool_name", "")
                if et == "react_action":
                    all_react_actions.append(tool)
                if any(p in et for p in ("action_bridge_fallback", "edit_application", "semantic_repair")):
                    bridge_events.add(et)
            if all_react_actions and all(t == "noop" for t in all_react_actions):
                analysis["llm_no_tool_call_in_react_loop"] = True
            if "action_bridge_fallback_skipped" in bridge_events:
                analysis["action_bridge_fallback_not_triggered"] = True
            if "semantic_repair_test_status_missing" in bridge_events:
                analysis["semantic_repair_test_status_missing"] = True
            if "semantic_repair_skipped" in bridge_events:
                analysis["semantic_repair_not_triggered"] = True
            if "action_bridge_fallback_started" in bridge_events:
                analysis["action_bridge_fallback_triggered"] = True
            if "action_bridge_fallback_patch_applied" in bridge_events:
                analysis["action_bridge_fallback_succeeded"] = True
            if "action_bridge_fallback_patch_failed" in bridge_events:
                analysis["action_bridge_fallback_failed"] = True
            if "action_bridge_fallback_no_patch" in bridge_events:
                analysis["action_bridge_fallback_no_patch"] = True
            if "edit_application_replace_lines_succeeded" in bridge_events:
                analysis["action_bridge_fallback_succeeded"] = True
            if "edit_application_apply_patch_succeeded" in bridge_events:
                analysis["action_bridge_fallback_succeeded"] = True
            if "edit_application_fallback_failed" in bridge_events:
                analysis["action_bridge_fallback_failed"] = True
        except Exception:
            pass

    if (edit_attempts > 0 or patch_attempts > 0) and diff_empty:
        analysis["failure_category"] = "edit_attempted_but_no_diff"
        analysis["edit_attempted_but_no_diff"] = True
        grounding_reads = analysis.get("edit_grounding_reads", 0)
        rewind_count = analysis.get("edit_rewind_count", 0)
        retry_attempts = analysis.get("edit_retry_attempts", 0)
        analysis["failure_reason"] = (
            f"edit_file was called ({edit_attempts} edits, {patch_attempts} patches) "
            f"but no diff was produced. Likely old_string mismatch. "
            f"Edit grounding/retry was attempted ({grounding_reads} grounding reads, "
            f"{rewind_count} rewinds, {retry_attempts} retries)."
        )
        if edit_failures > 0:
            analysis["failure_reason"] += f" ({edit_failures} edit failures)"
        if grounding_reads > 0:
            analysis["evidence"].append(
                f"source was re-read before edit ({grounding_reads} times), "
                f"but LLM still failed to generate matching old_string.")
        if not analysis.get("patch_intents_generated", 0):
            analysis["evidence"].append(
                "LLM used old_string edit instead of patch intent. "
                "Prefer replace_function for Python files.")
    elif analysis.get("function_signature_changed"):
        analysis["failure_category"] = "function_signature_changed"
        analysis["failure_reason"] = (
            "replace_function changed the function's input contract: tests pass original "
            "argument types, but new function expects different input."
        )
    elif analysis.get("critical_call_removed"):
        analysis["failure_category"] = "critical_call_removed"
        analysis["failure_reason"] = (
            "replace_function removed a critical call (e.g., json.loads, config.get). "
            "The replacement must preserve the original input parsing logic."
        )
    elif analysis.get("return_keys_removed"):
        analysis["failure_category"] = "return_keys_removed"
        analysis["failure_reason"] = (
            "replace_function removed return dict keys that existed in the original. "
            "Tests may depend on these keys."
        )
    elif edit_attempts > 0 and not diff_empty and task_result and not task_result.test_passed:
        analysis["failure_category"] = "edit_applied_but_tests_failed"
        analysis["failure_reason"] = (
            f"Code was changed ({edit_attempts} edits) but tests still fail. "
            f"Fix may be incorrect or incomplete."
        )
        if test_failure_detail:
            analysis["failure_reason"] += f" Test detail: {test_failure_detail}"
    elif llm_errors > 0:
        analysis["failure_category"] = "llm_api_error"
        analysis["failure_reason"] = f"LLM API errors detected ({llm_errors}). Check API connectivity."
    elif edit_attempts == 0 and patch_attempts == 0:
        # Check for skill action contract violation via trace events
        skill_required = any("skill_code_action_required" in e.get("event_type","")
                           for e in analysis.get("_all_events", []))
        code_action_missing = any("skill_code_action_missing" in e.get("event_type","")
                                  for e in analysis.get("_all_events", []))
        editor_failed = any("editor_agent_failed" in e.get("event_type","")
                           for e in analysis.get("_all_events", []))
        if editor_failed:
            analysis["failure_category"] = "editor_agent_failed"
            analysis["failure_reason"] = "EditorAgent was invoked but failed to produce a valid PatchIntent."
        elif skill_required and code_action_missing:
            analysis["failure_category"] = "skill_action_missing"
            analysis["failure_reason"] = (
                "Skill was matched and code_action_required=True, but no code-changing "
                "action was taken. LLM only explored without modifying code."
            )
        else:
            analysis["failure_category"] = "no_edit_attempted"
            analysis["failure_reason"] = "No edit_file or apply_patch calls were made. LLM did not attempt code changes."
    elif analysis.get("patch_intents_failed", 0) > 0 and analysis.get("patch_intents_applied", 0) == 0:
        analysis["failure_category"] = "patch_intent_invalid"
        analysis["failure_reason"] = "PatchIntent was generated but failed to apply. Check operation and arguments."
    elif edit_attempts > 0 and analysis.get("patch_intents_generated", 0) == 0 and diff_empty:
        # Used old_string but no patch intent was generated
        analysis["failure_category"] = "old_string_fallback_failed"
        analysis["failure_reason"] = (
            "old_string fallback failed. Prefer replace_function or apply_patch."
        )
    elif analysis.get("replace_function_validation_failures", 0) > 0:
        analysis["failure_category"] = "replace_function_validation_failed"
        analysis["failure_reason"] = (
            "replace_function failed validation: function signature was not preserved. "
            "File was rolled back to original."
        )
    elif analysis.get("function_signature_missing", False):
        analysis["failure_category"] = "function_signature_missing"
        analysis["failure_reason"] = (
            "replace_function removed or failed to preserve the target function signature. "
            "Check that new_code contains the complete function definition starting with 'def' or 'async def'."
        )
    elif analysis.get("edit_policy_selected_count", 0) > 0 and not analysis.get("robust_edit_method_used", False):
        analysis["failure_category"] = "edit_policy_violation"
        analysis["failure_reason"] = "Edit policy was selected but the actual edit method does not match."
    elif analysis.get("skill_mismatch", False):
        analysis["failure_category"] = "skill_mismatch"
        analysis["failure_reason"] = (
            "SkillMatcher selected a skill whose triggers contradict the task context. "
            f"Matched: {skill_matched}. Task contains anti-match keywords."
        )
    elif analysis.get("file_path_resolution_failure", False):
        analysis["failure_category"] = "file_path_resolution_failure"
        analysis["failure_reason"] = (
            "LLM used an incorrect file path (basename only vs nested path). "
            "The file exists in a subdirectory but was referenced without the subdirectory prefix."
        )
    elif analysis.get("no_tool_call", False):
        analysis["failure_category"] = "no_tool_call"
        analysis["failure_reason"] = (
            "All ReAct rounds produced 'noop' actions — LLM understood the task "
            "but never output a tool_call JSON in any round."
        )
    elif analysis.get("dependency_directory_pollution", False):
        analysis["failure_category"] = "dependency_directory_pollution"
        analysis["failure_reason"] = (
            "Glob or read_file results were polluted by dependency directories "
            "(e.g., .venv-smoke/site-packages). Exclude venv dirs from repo navigation."
        )
    elif analysis.get("target_function_inference_wrong_function", False):
        analysis["failure_category"] = "target_function_inference_wrong_function"
        inferred = analysis.get("_inferred_func", "unknown")
        expected = analysis.get("_test_func", "unknown")
        analysis["failure_reason"] = (
            f"Target function inference selected {inferred}, "
            f"but test evidence points to {expected}. "
            f"The inferred function may be a helper while the actual bug is in a public API function."
        )
    elif analysis.get("action_bridge_fallback_failed", False):
        analysis["failure_category"] = "action_bridge_fallback_failed"
        analysis["failure_reason"] = "Action bridge fallback triggered but patch generation or application failed."
    elif analysis.get("action_bridge_fallback_no_patch", False):
        analysis["failure_category"] = "action_bridge_fallback_failed"
        analysis["failure_reason"] = "Action bridge fallback triggered but EditorAgent produced no valid PatchIntent."
    elif analysis.get("action_bridge_fallback_succeeded", False) and edit_attempts == 0:
        analysis["failure_category"] = "action_bridge_fallback_succeeded_but_no_diff"
        analysis["failure_reason"] = "Action bridge fallback reported success but no diff was produced."
    elif analysis.get("semantic_repair_test_status_missing", False):
        analysis["failure_category"] = "semantic_repair_test_status_missing"
        analysis["failure_reason"] = "test_passed field was missing from result dict. Direct ReAct edit produced diff but verification was not stored."
    elif analysis.get("semantic_repair_not_triggered", False):
        analysis["failure_category"] = "semantic_repair_not_triggered"
        analysis["failure_reason"] = "Code was changed and tests failed but semantic repair retry was not triggered. Check skip_reason."
    elif analysis.get("action_bridge_fallback_not_triggered", False):
        analysis["failure_category"] = "action_bridge_fallback_not_triggered"
        analysis["failure_reason"] = "ReAct loop produced no code action but action bridge fallback did not trigger. Check skip_reason in trace."
    elif analysis.get("llm_no_tool_call_in_react_loop", False):
        analysis["failure_category"] = "llm_no_tool_call_in_react_loop"
        analysis["failure_reason"] = "All ReAct loop rounds produced noop — LLM never output a tool_call in any round."
    else:
        analysis["failure_category"] = "unknown"
        analysis["failure_reason"] = "Failure reason could not be determined from trace."

    analysis["edit_attempts"] = edit_attempts
    analysis["patch_attempts"] = patch_attempts
    analysis["edit_failures"] = edit_failures
    analysis["diff_empty"] = diff_empty

    return analysis
