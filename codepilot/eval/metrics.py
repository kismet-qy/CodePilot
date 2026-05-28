"""
Eval Metrics - computes aggregate statistics across benchmark runs.
"""

from __future__ import annotations

from ..core.models import TaskResult, EvalResult


def compute_metrics(results: list[TaskResult]) -> EvalResult:
    """Compute aggregate eval metrics from a list of task results."""
    total = len(results)
    if total == 0:
        return EvalResult()

    baseline_passed = sum(1 for r in results if r.baseline_ok)
    success_tasks = sum(1 for r in results if r.status.value == "success")
    test_passed = sum(1 for r in results if r.test_passed)
    total_duration = sum(r.duration_ms for r in results)
    total_system_steps = sum(r.system_steps for r in results)
    total_edit_calls = sum(r.edit_calls for r in results)
    total_test_runs = sum(r.test_runs for r in results)
    total_agent_tool_calls = sum(r.agent_tool_calls for r in results)
    total_retries = sum(r.retries for r in results)
    total_tool_calls = sum(r.tool_call_count for r in results)

    return EvalResult(
        total_tasks=total,
        baseline_passed_tasks=baseline_passed,
        success_tasks=success_tasks,
        success_rate=success_tasks / total,
        test_pass_rate=test_passed / total,
        avg_duration_ms=total_duration / total,
        avg_system_steps=total_system_steps / total,
        avg_edit_calls=total_edit_calls / total,
        avg_test_runs=total_test_runs / total,
        avg_agent_tool_calls=total_agent_tool_calls / total,
        avg_retries=total_retries / total,
        avg_tool_calls=total_tool_calls / total,
        per_task=results,
    )


def format_eval_report(eval_result: EvalResult) -> str:
    """Format eval results as a markdown report with extended table."""
    lines = [
        "# CodePilot Benchmark Eval Report",
        "",
        "## Per-Task Results",
        "",
        "| task_id | repo | workspace | baseline_ok | success | test_passed | "
        "duration_ms | system_steps | edit_calls | test_runs | agent_tool_calls | retries |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for task in eval_result.per_task:
        success_icon = "PASS" if task.status.value == "success" else "FAIL"
        test_icon = "PASS" if task.test_passed else "FAIL"
        baseline_icon = "OK" if task.baseline_ok else "FAIL"
        ws_name = task.workspace_path.name if task.workspace_path else "-"
        lines.append(
            f"| {task.task_id} | {task.repo_path.name} | {ws_name} | "
            f"{baseline_icon} | {success_icon} | {test_icon} | "
            f"{task.duration_ms} | {task.system_steps} | {task.edit_calls} | "
            f"{task.test_runs} | {task.agent_tool_calls} | {task.retries} |"
        )

    lines.extend([
        "",
        "## Summary",
        f"- **Total Tasks**: {eval_result.total_tasks}",
        f"- **Baseline Passed**: {eval_result.baseline_passed_tasks}",
        f"- **Success Tasks**: {eval_result.success_tasks}",
        f"- **Success Rate**: {eval_result.success_rate:.1%}",
        f"- **Test Pass Rate**: {eval_result.test_pass_rate:.1%}",
        f"- **Avg Duration**: {eval_result.avg_duration_ms:.0f}ms",
        f"- **Avg System Steps**: {eval_result.avg_system_steps:.1f}",
        f"- **Avg Edit Calls**: {eval_result.avg_edit_calls:.1f}",
        f"- **Avg Test Runs**: {eval_result.avg_test_runs:.1f}",
        f"- **Avg Agent Tool Calls**: {eval_result.avg_agent_tool_calls:.1f}",
        f"- **Avg Retries**: {eval_result.avg_retries:.1f}",
        "",
        "## Per-Task Detail",
        "",
    ])

    for i, task in enumerate(eval_result.per_task, 1):
        status_icon = "PASS" if task.test_passed else "FAIL"
        lines.append(f"### {i}. {task.task_id} [{status_icon}]")
        lines.append(f"- **Repo**: {task.repo_path}")
        if task.workspace_path:
            lines.append(f"- **Workspace**: {task.workspace_path}")
        lines.append(f"- **Task**: {task.task_prompt}")
        lines.append(f"- **Test**: {task.test_command}")
        lines.append(f"- **Baseline OK**: {task.baseline_ok}")
        lines.append(f"- **Test Passed**: {task.test_passed}")
        lines.append(f"- **Duration**: {task.duration_ms}ms")
        lines.append(f"- **System Steps**: {task.system_steps}")
        lines.append(f"- **Edit Calls**: {task.edit_calls}")
        lines.append(f"- **Test Runs**: {task.test_runs}")
        lines.append(f"- **Agent Tool Calls**: {task.agent_tool_calls}")
        lines.append(f"- **Retries**: {task.retries}")
        if task.error_message:
            lines.append(f"- **Error**: {task.error_message}")
        lines.append("")

    return "\n".join(lines)
