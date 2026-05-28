"""
Real Experiment Runner v0.2.1 — small-scale real LLM strategy comparison.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from ..config import Config
from ..core.models import TaskConfig, TaskResult
from ..core.task_runner import TaskRunner
from .workspace import prepare_eval_workspace
from .baseline_checker import check_buggy_baseline


DEFAULT_TASKS = [
    "buggy_string_utils",
    "buggy_config",
    "buggy_json_parser",
    "buggy_async",
    "buggy_pagination",
]

DEFAULT_STRATEGIES = ["react", "react_skill", "multi_agent"]


def run_real_experiment(
    model: str,
    base_url: str,
    api_key: str,
    task_names: list[str] = None,
    strategies: list[str] = None,
    runs_dir: Path = None,
) -> dict[str, Any]:
    """Run small-scale real LLM strategy comparison."""
    task_names = task_names or DEFAULT_TASKS
    strategies = strategies or DEFAULT_STRATEGIES
    runs_dir = runs_dir or Path("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    task_repo_map = {t: f"./examples/{t}" for t in task_names}

    for task_name in task_names:
        for strategy in strategies:
            source_repo = Path(task_repo_map[task_name]).resolve()
            task_id = f"real_{task_name}_{strategy}"
            print(f"\n[{strategy}] {task_name} ...")

            # Baseline check
            baseline = check_buggy_baseline(source_repo, task_id)
            if not baseline["ok"]:
                results.append({
                    "task": task_name, "strategy": strategy, "model": model,
                    "success": False, "test_passed": False, "duration_ms": 0,
                    "llm_requests": 0, "edit_calls": 0, "final_status": "baseline_failed",
                    "error": baseline["message"],
                })
                continue

            # Isolated workspace
            workspace = prepare_eval_workspace(task_id, source_repo, runs_dir)
            task_run_dir = runs_dir / task_id

            start = time.time()
            config = TaskConfig(
                repo_path=workspace,
                task_prompt=_get_task_prompt(task_name),
                test_command="pytest",
                task_id=task_id,
                model=model,
                base_url=base_url,
                api_key=api_key,
                mock_llm=False,
                max_rounds=6,
                run_dir=task_run_dir,
                workspace_path=workspace,
                original_repo_name=source_repo.name,
                mode=strategy,
                enable_reviewer=(strategy == "multi_agent"),
            )

            try:
                runner = TaskRunner(config)
                task_result = runner.run()
                end_time = time.time()
                duration_ms = task_result.duration_ms or int((end_time - start) * 1000)

                # Properly extract all metrics from trace and diff
                metrics = _extract_metrics(task_run_dir)
                failure_reason = _extract_failure_reason(task_run_dir, task_result)

                success = task_result.test_passed and metrics.get("diff_non_empty", False)
                results.append({
                    "task": task_name, "strategy": strategy, "model": model,
                    "success": success,
                    "test_passed": task_result.test_passed,
                    "duration_ms": duration_ms,
                    "llm_requests": metrics["llm_requests"],
                    "edit_calls": metrics["edit_calls"],
                    "write_calls": metrics["write_calls"],
                    "patch_calls": metrics["patch_calls"],
                    "changed_files_count": metrics["changed_files_count"],
                    "diff_non_empty": metrics["diff_non_empty"],
                    "test_runs": metrics["test_runs"],
                    "final_status": task_result.status.value,
                    "failure_reason": failure_reason if not success else "",
                })
                status_str = "PASS" if success else "FAIL"
                print(f"  -> {status_str} ({duration_ms}ms, {metrics['llm_requests']} LLM, "
                      f"{metrics['edit_calls']} edits, {metrics['changed_files_count']} files changed)")
                if failure_reason and not success:
                    print(f"     reason: {failure_reason[:120]}")

            except Exception as e:
                results.append({
                    "task": task_name, "strategy": strategy, "model": model,
                    "success": False, "test_passed": False, "duration_ms": 0,
                    "llm_requests": 0, "edit_calls": 0, "write_calls": 0,
                    "patch_calls": 0, "changed_files_count": 0, "diff_non_empty": False,
                    "test_runs": 0, "final_status": "error",
                    "failure_reason": f"Exception: {str(e)[:200]}",
                })
                print(f"  -> ERROR: {e}")

    # Build report
    report = _build_real_experiment_report(results, task_names, strategies, model)
    report_path = runs_dir / "real_experiment_report.md"
    report_path.write_text(report, encoding="utf-8")

    return {
        "results": results,
        "report_path": str(report_path),
        "total": len(results),
        "passed": sum(1 for r in results if r.get("test_passed")),
    }


def _extract_metrics(run_dir: Path) -> dict[str, Any]:
    """Extract all metrics from trace.jsonl and diff.patch in a run directory."""
    metrics = {
        "llm_requests": 0, "edit_calls": 0, "write_calls": 0,
        "patch_calls": 0, "changed_files_count": 0, "diff_non_empty": False,
        "test_runs": 0,
    }

    # Parse trace.jsonl
    trace_file = run_dir / "trace.jsonl"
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

                if et in ("llm_request", "subagent_llm_request"):
                    metrics["llm_requests"] += 1
                if tool == "edit_file" and et in ("tool_call", "react_action"):
                    metrics["edit_calls"] += 1
                if tool == "write_file" and et in ("tool_call", "react_action"):
                    metrics["write_calls"] += 1
                if tool in ("edit_file", "write_file") and et in ("tool_call", "react_action"):
                    metrics["patch_calls"] += 1
                if et in ("test_started", "test_finished"):
                    metrics["test_runs"] += 1
        except Exception:
            pass

    # Check diff.patch
    diff_file = run_dir / "diff.patch"
    if diff_file.exists():
        diff_content = diff_file.read_text(encoding="utf-8")
        if diff_content.strip() and diff_content.strip() != "# No changes detected":
            metrics["diff_non_empty"] = True
            # Count changed files from diff
            import re
            metrics["changed_files_count"] = len(set(
                m.group(1) for m in re.finditer(r'diff --git a/(.+) b/', diff_content)
            ))

    # Also count from subagent output files
    subagents_dir = run_dir / "subagents"
    coder_file = subagents_dir / "coder_output.json"
    if coder_file.exists():
        try:
            coder = json.loads(coder_file.read_text(encoding="utf-8"))
            if coder.get("old_string") and coder.get("target_file"):
                if metrics["edit_calls"] == 0:
                    metrics["edit_calls"] = 1
                    metrics["patch_calls"] = max(metrics["patch_calls"], 1)
        except Exception:
            pass

    return metrics


def _extract_failure_reason(run_dir: Path, task_result: Any) -> str:
    """Extract the best failure reason from output files. Never returns None."""
    # Priority 1: Exception error message
    if task_result.error_message:
        return task_result.error_message[:300]

    # Priority 2: Test report failure — extract specific error
    test_report = run_dir / "test_report.md"
    if test_report.exists():
        content = test_report.read_text(encoding="utf-8")
        if "FAILED" in content:
            # Extract specific failure lines from stderr section
            in_stderr = False
            failures: list[str] = []
            for line in content.split("\n"):
                if "## stderr" in line:
                    in_stderr = True
                    continue
                if in_stderr:
                    stripped = line.strip()
                    if stripped.startswith("##"):
                        break
                    # Capture FAILED/Error/assert lines
                    if any(kw in stripped for kw in ("FAILED", "Error", "AssertionError", "assert ")):
                        short = stripped[:200]
                        if short not in failures:
                            failures.append(short)
            if failures:
                return f"test_failed: {'; '.join(failures[:3])}"
            # Fallback: check stdout
            for line in content.split("\n"):
                if "= short test summary" in line:
                    return f"test_failed: {line.strip()[:200]}"
            return "test_failed: see test_report.md for details"

    # Priority 3: Last error from trace
    trace_file = run_dir / "trace.jsonl"
    if trace_file.exists():
        try:
            last_error = ""
            for line in trace_file.read_text(encoding="utf-8").strip().split("\n"):
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                    if event.get("success") is False:
                        last_error = event.get("error", "") or event.get("output_summary", "") or last_error
                    if event.get("event_type") in ("llm_error", "llm_parse_error", "task_failed"):
                        last_error = event.get("error", "") or event.get("message", "") or last_error
                except json.JSONDecodeError:
                    pass
            if last_error:
                return f"trace_error: {last_error[:200]}"
        except Exception:
            pass

    # Priority 4: Check if diff is empty
    diff_file = run_dir / "diff.patch"
    if diff_file.exists():
        diff = diff_file.read_text(encoding="utf-8")
        if diff.strip() == "# No changes detected" or not diff.strip():
            return "no_code_edit_detected: diff.patch is empty"

    # Priority 5: Check if max rounds reached
    if trace_file.exists():
        try:
            react_final_count = 0
            for line in trace_file.read_text(encoding="utf-8").strip().split("\n"):
                if '"react_final"' in line:
                    react_final_count += 1
            if react_final_count > 0 and not task_result.test_passed:
                return "max_rounds_reached: ReAct loop completed without passing tests"
        except Exception:
            pass

    # Priority 6: Task status
    if not task_result.test_passed:
        return f"test_failed: exit_code={task_result.exit_code}"

    return "unknown_failure"


def _get_task_prompt(task_name: str) -> str:
    prompts = {
        "buggy_string_utils": "Fix is_palindrome in string_utils.py: make it case-insensitive by changing return s == s[::-1] to return s.lower() == s[::-1].lower(). Run pytest.",
        "buggy_config": "Fix get_timeout in config_loader.py: change config.get(\"timeout\") to config.get(\"timeout\", 30). Run pytest.",
        "buggy_json_parser": "Fix parse_user in json_parser.py: change data[\"name\"] to data.get(\"name\", \"unknown\"). Run pytest.",
        "buggy_async": "Fix fetch_user_name in async_service.py: add missing await keyword. Run pytest.",
        "buggy_pagination": "Fix paginate in pagination.py: correct the offset calculation. Run pytest.",
        "buggy_order_total": "Fix calculate_total in order_total.py: apply discount field. Run pytest.",
        "buggy_calculator": "Fix divide in calculator.py: replace * with /. Run pytest.",
    }
    return prompts.get(task_name, f"Fix the bug in {task_name}. Run pytest.")


def _build_real_experiment_report(
    results: list[dict[str, Any]],
    task_names: list[str],
    strategies: list[str],
    model: str,
) -> str:
    """Generate real_experiment_report.md."""
    lines = [
        "# Real LLM Experiment Report",
        "",
        f"**Model**: {model}",
        f"**Tasks**: {len(task_names)}",
        f"**Strategies**: {len(strategies)}",
        "",
        "## Per-Task Results",
        "",
        "| task | strategy | success | test_passed | duration_ms | llm_requests | edit_calls | write_calls | patch_calls | changed_files | diff_non_empty | final_status | failure_reason |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        lines.append(
            f"| {r['task']} | {r['strategy']} | "
            f"{r['success']} | {r['test_passed']} | {r['duration_ms']} | "
            f"{r['llm_requests']} | {r['edit_calls']} | {r['write_calls']} | {r['patch_calls']} | "
            f"{r['changed_files_count']} | {r['diff_non_empty']} | {r['final_status']} | "
            f"{r.get('failure_reason', '')[:80]} |"
        )

    # Strategy summary
    lines.extend([
        "",
        "## Strategy Summary",
        "",
        "| strategy | tasks | success_rate | test_pass_rate | avg_duration_ms | avg_llm_requests | avg_edit_calls | avg_patch_calls | avg_changed_files |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for strategy_obj in strategies:
        s_results = [r for r in results if r["strategy"] == strategy_obj]
        total = len(s_results)
        if total == 0:
            continue
        passed = sum(1 for r in s_results if r.get("success"))
        test_passed = sum(1 for r in s_results if r.get("test_passed"))
        dur = sum(r.get("duration_ms", 0) for r in s_results) / total
        llm = sum(r.get("llm_requests", 0) for r in s_results) / total
        edits = sum(r.get("edit_calls", 0) for r in s_results) / total
        patches = sum(r.get("patch_calls", 0) for r in s_results) / total
        files = sum(r.get("changed_files_count", 0) for r in s_results) / total
        lines.append(
            f"| {strategy_obj} | {total} | {passed/total:.1%} | {test_passed/total:.1%} | "
            f"{dur:.0f} | {llm:.1f} | {edits:.1f} | {patches:.1f} | {files:.1f} |"
        )

    # Failed tasks
    failed = [r for r in results if not r.get("success")]
    if failed:
        lines.extend([
            "",
            "## Failures and Reasons",
            "",
        ])
        for f in failed:
            reason = f.get("failure_reason", "unknown_failure")
            lines.append(f"- **{f['task']} [{f['strategy']}]**: {reason}")

    lines.extend([
        "",
        "## Best Strategy By Task",
        "",
    ])
    for task_name in task_names:
        t_results = [r for r in results if r["task"] == task_name and r.get("test_passed")]
        if t_results:
            best = min(t_results, key=lambda r: r.get("duration_ms", 999999))
            lines.append(f"- **{task_name}**: {best['strategy']} ({best['duration_ms']}ms)")
        else:
            lines.append(f"- **{task_name}**: ALL FAILED")

    return "\n".join(lines)
