"""
Benchmark Runner - executes multiple tasks from a benchmark file.

Uses isolated workspaces so eval never pollutes examples/ originals.
Runs baseline checks before each task to verify the source repo is still buggy.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from ..core.models import TaskConfig, TaskResult, BenchmarkTask, EvalResult
from ..core.task_runner import TaskRunner
from .metrics import compute_metrics, format_eval_report
from .workspace import prepare_eval_workspace
from .baseline_checker import check_buggy_baseline


def load_benchmark(file_path: Path) -> list[BenchmarkTask]:
    """Load benchmark tasks from a JSON file."""
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    tasks: list[BenchmarkTask] = []
    for item in data:
        tasks.append(BenchmarkTask(
            id=item["id"],
            repo=item["repo"],
            task=item["task"],
            test=item["test"],
            expected_success=item.get("expected_success", True),
        ))
    return tasks


def run_benchmark(
    benchmark_file: Path,
    model: str = "deepseek-chat",
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    mock_llm: bool = False,
    runs_dir: Optional[Path] = None,
) -> EvalResult:
    """Run all tasks in a benchmark file and return aggregate results."""
    benchmark_file = benchmark_file.resolve()
    runs_dir = (runs_dir or Path("runs")).resolve()

    project_root = benchmark_file.parent.parent
    tasks = load_benchmark(benchmark_file)
    results: list[TaskResult] = []

    for i, bt in enumerate(tasks):
        print(f"\n[{i + 1}/{len(tasks)}] Running: {bt.id}")

        # Resolve the source repo (examples/ original — never modified)
        source_repo = (project_root / bt.repo).resolve()

        # --- baseline check ---
        baseline_result = check_buggy_baseline(source_repo, bt.id)
        baseline_ok = baseline_result["ok"]
        if not baseline_ok:
            print(f"  !! Baseline FAILED: {baseline_result['message']}")
            # Create a failed result and continue (don't fail-fast)
            from ..core.models import TaskStatus
            result = TaskResult(
                task_id=bt.id,
                status=TaskStatus.FAILED,
                repo_path=source_repo,
                task_prompt=bt.task,
                test_command=bt.test,
                baseline_ok=False,
                error_message=baseline_result["message"],
            )
            results.append(result)
            print(f"  -> SKIP (baseline broken)")
            continue

        print(f"  Baseline: OK")

        # --- prepare isolated workspace ---
        workspace_path = prepare_eval_workspace(bt.id, source_repo, runs_dir)
        print(f"  Workspace: {workspace_path}")

        # --- run task in workspace ---
        task_run_dir = runs_dir / bt.id
        config = TaskConfig(
            repo_path=workspace_path,
            task_prompt=bt.task,
            test_command=bt.test,
            task_id=bt.id,
            model=model,
            base_url=base_url,
            api_key=api_key,
            mock_llm=mock_llm,
            run_dir=task_run_dir,
            workspace_path=workspace_path,
            original_repo_name=source_repo.name,
        )

        runner = TaskRunner(config)
        result = runner.run()

        # Set workspace and baseline info on result
        result.workspace_path = workspace_path
        result.baseline_ok = baseline_ok
        result.repo_path = source_repo  # Report shows original source, not workspace

        # Collect extended metrics from trace
        _collect_extended_metrics(result, config)

        results.append(result)

        status = "PASS" if result.test_passed else "FAIL"
        print(f"  -> {status} ({result.duration_ms}ms, "
              f"{result.system_steps} steps, {result.edit_calls} edits, "
              f"{result.retries} retries)")

    eval_result = compute_metrics(results)

    report_path = runs_dir / "eval_report.md"
    report_path.write_text(format_eval_report(eval_result), encoding="utf-8")

    print(f"\nEval complete: {eval_result.success_tasks}/{eval_result.total_tasks} passed "
          f"({eval_result.success_rate:.1%}), "
          f"test pass rate: {eval_result.test_pass_rate:.1%}")

    return eval_result


def _collect_extended_metrics(result: TaskResult, config: TaskConfig) -> None:
    """Read trace.jsonl and compute extended metrics from events."""
    trace_file = config.run_dir / "trace.jsonl" if config.run_dir else None
    if not trace_file or not trace_file.exists():
        return

    try:
        entries = []
        with open(trace_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass

        result.system_steps = len(entries)
        result.edit_calls = sum(
            1 for e in entries if e.get("event_type") in ("file_edited", "tool_call")
        )
        result.test_runs = sum(
            1 for e in entries if e.get("event_type") in ("test_started", "test_finished")
        )
        result.agent_tool_calls = sum(
            1 for e in entries
            if e.get("event_type") == "tool_call" and e.get("tool_name") in (
                "read_file", "write_file", "edit_file", "grep", "glob", "bash"
            )
        )
        result.diff_generated = any(
            e.get("event_type") == "diff_generated" and e.get("has_changes")
            for e in entries
        )
    except Exception:
        pass
