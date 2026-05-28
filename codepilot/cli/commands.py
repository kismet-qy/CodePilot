"""
CLI Commands - implementations for all CodePilot v0.2 subcommands.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from ..config import Config
from ..core.models import TaskConfig
from ..core.task_runner import TaskRunner
from ..eval.benchmark_runner import run_benchmark
from ..eval.experiment_runner import run_experiment
from ..eval.workspace import prepare_eval_workspace
from ..llm.client import LLMConfigError


# ============================================================
# doctor
# ============================================================

def cmd_doctor(args: argparse.Namespace, config: Config) -> None:
    """Diagnostic check: verify all CodePilot components are functional."""
    print("=== CodePilot v0.2 Doctor ===\n")

    checks: list[tuple[str, bool, str]] = []

    # 1. Config
    try:
        _ = config.model
        checks.append(("Config", True, f"model={config.model}, mock_llm={config.mock_llm}"))
    except Exception as e:
        checks.append(("Config", False, str(e)))

    # 2. LLM Client (mock)
    try:
        from ..llm.client import LLMClient
        client = LLMClient(mock_llm=True)
        _ = client.chat([{"role": "user", "content": "test"}])
        checks.append(("LLM Client (mock)", True, "created and responded"))
    except Exception as e:
        checks.append(("LLM Client (mock)", False, str(e)))

    # 2b. LLM Client (real config)
    llm_ready = config.real_llm_ready()
    if config.mock_llm:
        checks.append(("LLM Client (real)", True, "skipped in MOCK_LLM mode"))
    elif llm_ready:
        checks.append(("LLM Client (real)", True,
                       f"model={config.model}, base_url={config.base_url}, "
                       f"api_key={'***' + str(config.api_key)[-4:] if config.api_key else 'N/A'}"))
    else:
        checks.append(("LLM Client (real)", True,
                       "not configured — set OPENAI_API_KEY and OPENAI_BASE_URL for real LLM mode"))

    # 3. Tools
    try:
        from ..tools.file_tools import get_schemas as file_schemas
        from ..tools.edit_tools import get_schemas as edit_schemas
        from ..tools.search_tools import get_schemas as search_schemas
        from ..tools.shell_tools import get_schemas as shell_schemas
        total = len(file_schemas()) + len(edit_schemas()) + len(search_schemas()) + len(shell_schemas())
        checks.append(("Tool Schemas", True, f"{total} tools"))
    except Exception as e:
        checks.append(("Tool Schemas", False, str(e)))

    # 4. ReAct Runtime
    try:
        from ..react.runtime import ReActRuntime
        checks.append(("ReAct Runtime", True, "importable"))
    except Exception as e:
        checks.append(("ReAct Runtime", False, str(e)))

    # 5. Context Engine
    try:
        from ..context import ContextEngine
        checks.append(("Context Engine", True, "importable"))
    except Exception as e:
        checks.append(("Context Engine", False, str(e)))

    # 6. Skill Registry
    try:
        from ..skills import SkillRegistry
        reg = SkillRegistry()
        skills = reg.list_skills()
        checks.append(("Skill Registry", True, f"{len(skills)} skills loaded"))
    except Exception as e:
        checks.append(("Skill Registry", False, str(e)))

    # 7. Subagent Lite
    try:
        from ..agents import AgentManager
        checks.append(("Subagent Lite", True, "5 agents importable"))
    except Exception as e:
        checks.append(("Subagent Lite", False, str(e)))

    # 8. MCP Integration
    try:
        from ..mcp import MCPClient
        checks.append(("MCP Integration", True, "importable"))
    except Exception as e:
        checks.append(("MCP Integration", False, str(e)))

    # 9. Async Engine
    try:
        from ..async_engine import TaskQueue
        checks.append(("Async Engine", True, "importable"))
    except Exception as e:
        checks.append(("Async Engine", False, str(e)))

    # 10. Security Scanner
    try:
        from ..guard.security_scan import SecurityScanner
        scanner = SecurityScanner()
        result = scanner.quick_scan("print('hello')")
        checks.append(("Security Scanner", True, f"risk={result['risk_level']}"))
    except Exception as e:
        checks.append(("Security Scanner", False, str(e)))

    # 11. Experiment Runner
    try:
        from ..eval.experiment_runner import run_experiment
        checks.append(("Experiment Runner", True, "importable"))
    except Exception as e:
        checks.append(("Experiment Runner", False, str(e)))

    # Summary
    passed = sum(1 for _, ok, _ in checks if ok)
    total = len(checks)
    all_ok = passed == total

    for name, ok, detail in checks:
        icon = "OK" if ok else "FAIL"
        print(f"  [{icon}] {name}: {detail}")

    print(f"\n  Result: {passed}/{total} checks passed")
    print(f"  Version: v0.2.0")
    print(f"  Mode: {'MOCK_LLM' if config.mock_llm else 'REAL'}")

    sys.exit(0 if all_ok else 1)


# ============================================================
# run
# ============================================================

def cmd_run(args: argparse.Namespace, config: Config) -> None:
    """Execute the 'run' subcommand."""
    original_repo = Path(args.repo).resolve()
    if not original_repo.exists():
        print(f"Error: Repository not found: {original_repo}", file=sys.stderr)
        sys.exit(1)

    mode = getattr(args, "mode", "naive")
    force_isolate = getattr(args, "isolate", False)
    repo_name = original_repo.name

    # Auto-isolate: if repo is under examples/, use workspace
    from ..eval.workspace import is_examples_repo, prepare_run_workspace, check_baseline_guard

    workspace_path = None
    actual_repo = original_repo

    if is_examples_repo(original_repo) or force_isolate:
        # Baseline guard
        if is_examples_repo(original_repo):
            guard = check_baseline_guard(original_repo)
            if not guard.get("ok", False):
                print(f"Error: Example baseline appears modified.", file=sys.stderr)
                print(f"  {guard.get('message', '')}", file=sys.stderr)
                print(f"  Restore examples before running.", file=sys.stderr)
                sys.exit(1)

        task_id = f"task_{repo_name}"
        workspace_path = prepare_run_workspace(task_id, original_repo, config.runs_dir)
        actual_repo = workspace_path
        print(f"=== CodePilot v0.2 Task Runner ===")
        print(f"  Original Repo: {original_repo}")
        print(f"  Workspace Repo: {actual_repo}")
    else:
        print(f"=== CodePilot v0.2 Task Runner ===")

    task_config = TaskConfig(
        repo_path=actual_repo,
        task_prompt=args.task,
        test_command=args.test,
        model=args.model or config.model,
        base_url=args.base_url or config.base_url,
        api_key=args.api_key or config.api_key,
        mock_llm=config.mock_llm,
        max_rounds=config.max_rounds,
        run_dir=config.runs_dir / f"task_{repo_name}",
        mode=mode,
        enable_reviewer=(mode == "multi-agent"),
        workspace_path=workspace_path,
        original_repo_name=repo_name,
    )

    print(f"  Mode: {mode}")
    print(f"  LLM: {'MOCK' if config.mock_llm else 'REAL'}")
    print(f"  Repo: {task_config.repo_path}")
    print(f"  Task: {task_config.task_prompt}")
    print(f"  Test: {task_config.test_command}")
    print()

    runner = TaskRunner(task_config)
    result = runner.run()

    print("\n=== Task Complete ===")
    print(f"  Status: {result.status.value}")
    print(f"  Test Passed: {result.test_passed}")
    print(f"  Duration: {result.duration_ms}ms")
    if result.error_message:
        print(f"  Error: {result.error_message}")
    print("\nOutputs:")
    for label, path in [
        ("Plan", task_config.run_dir / "plan.md" if task_config.run_dir else None),
        ("Trace", task_config.run_dir / "trace.jsonl" if task_config.run_dir else None),
        ("Diff", result.diff_file),
        ("Test Report", result.test_report_file),
        ("Final Report", result.final_report_file),
    ]:
        if path and path.exists():
            print(f"  - {label}: {path}")

    sys.exit(0 if result.test_passed else 1)


# ============================================================
# eval
# ============================================================

def cmd_eval(args: argparse.Namespace, config: Config) -> None:
    """Execute the 'eval' subcommand."""
    benchmark_file = Path(args.benchmark).resolve()
    if not benchmark_file.exists():
        print(f"Error: Benchmark file not found: {benchmark_file}", file=sys.stderr)
        sys.exit(1)

    print("=== CodePilot Benchmark Eval ===")
    print(f"  Mode: {'MOCK_LLM' if config.mock_llm else 'REAL'}")
    print(f"  Benchmark: {benchmark_file}")
    print()

    result = run_benchmark(
        benchmark_file=benchmark_file,
        model=args.model or config.model,
        base_url=args.base_url or config.base_url,
        api_key=args.api_key or config.api_key,
        mock_llm=config.mock_llm,
        runs_dir=config.runs_dir,
    )

    print("\n=== Eval Summary ===")
    print(f"  Total Tasks: {result.total_tasks}")
    print(f"  Success Rate: {result.success_rate:.1%}")
    print(f"  Test Pass Rate: {result.test_pass_rate:.1%}")
    print(f"  Avg Duration: {result.avg_duration_ms:.0f}ms")

    sys.exit(0 if result.success_rate >= 0.5 else 1)


# ============================================================
# experiment
# ============================================================

def cmd_experiment(args: argparse.Namespace, config: Config) -> None:
    """Execute the 'experiment' subcommand."""
    benchmark_file = Path(args.benchmark).resolve()
    if not benchmark_file.exists():
        print(f"Error: Benchmark file not found: {benchmark_file}", file=sys.stderr)
        sys.exit(1)

    strategies = [s.strip() for s in args.strategies.split(",")]

    print("=== CodePilot Experiment ===")
    print(f"  Strategies: {strategies}")
    print(f"  Benchmark: {benchmark_file}")
    print(f"  LLM: {'MOCK' if config.mock_llm else 'REAL'}")
    print()

    result = run_experiment(
        benchmark_file=benchmark_file,
        strategies=strategies,
        mock_llm=config.mock_llm,
        runs_dir=config.runs_dir,
    )

    print(f"\nExperiment report: {result['report_path']}")
    sys.exit(0)


# ============================================================
# real-experiment
# ============================================================

def cmd_real_experiment(args: argparse.Namespace, config: Config) -> None:
    """Execute the 'real-experiment' subcommand."""
    model = args.model or config.model
    base_url = args.base_url or config.base_url
    api_key = args.api_key or config.api_key

    if not api_key or not base_url:
        print("Error: real-experiment requires real LLM configuration.", file=sys.stderr)
        print("  Set: OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL", file=sys.stderr)
        print("  Or use --model, --base-url, --api-key flags", file=sys.stderr)
        sys.exit(1)

    task_names = [t.strip() for t in args.tasks.split(",")]
    strategies = [s.strip() for s in args.strategies.split(",")]

    print("=== CodePilot Real Experiment ===")
    print(f"  Model: {model}")
    print(f"  Base URL: {base_url}")
    print(f"  Tasks: {task_names}")
    print(f"  Strategies: {strategies}")
    print()

    from ..eval.real_experiment import run_real_experiment

    result = run_real_experiment(
        model=model,
        base_url=base_url,
        api_key=api_key,
        task_names=task_names,
        strategies=strategies,
        runs_dir=config.runs_dir,
    )

    print(f"\n=== Real Experiment Complete ===")
    print(f"  Total: {result['total']}")
    print(f"  Passed: {result['passed']}")
    print(f"  Report: {result['report_path']}")

    sys.exit(0 if result['passed'] > 0 else 1)


# ============================================================
# real-smoke
# ============================================================

def cmd_real_smoke(args: argparse.Namespace, config: Config) -> None:
    """Execute the 'real-smoke' subcommand."""
    if config.mock_llm:
        print("Error: real-smoke requires MOCK_LLM=false", file=sys.stderr)
        sys.exit(1)

    model = args.model or config.model
    base_url = args.base_url or config.base_url
    api_key = args.api_key or config.api_key
    mode = getattr(args, "mode", "react")

    missing: list[str] = []
    if not api_key:
        missing.append("OPENAI_API_KEY")
    if not base_url:
        missing.append("OPENAI_BASE_URL")

    if missing:
        print(f"Error: Real LLM mode requires: {', '.join(missing)}", file=sys.stderr)
        sys.exit(1)

    print("=== CodePilot Real LLM Smoke Test ===")
    print(f"  Model: {model}")
    print(f"  Base URL: {base_url}")
    print(f"  Mode: {mode}")

    from ..llm.client import LLMClient
    try:
        client = LLMClient(model=model, base_url=base_url, api_key=api_key, mock_llm=False)
        client.validate_config()
        print("  LLM Config: OK")
    except LLMConfigError as e:
        print(f"  LLM Config: FAILED - {e}")
        sys.exit(1)

    source_repo = Path(args.repo).resolve()
    target_run_dir = config.runs_dir / f"smoke_{Path(args.repo).name}"
    workspace = prepare_eval_workspace(f"smoke_{Path(args.repo).name}", source_repo, config.runs_dir)
    print(f"  Workspace: {workspace}")

    task_config = TaskConfig(
        repo_path=workspace,
        task_prompt=args.task,
        test_command=args.test,
        task_id=f"smoke_{Path(args.repo).name}",
        model=model,
        base_url=base_url,
        api_key=api_key,
        mock_llm=False,
        max_rounds=config.max_rounds,
        run_dir=target_run_dir,
        workspace_path=workspace,
        mode=mode,
    )

    runner = TaskRunner(task_config)
    result = runner.run()

    print("\n=== Smoke Test Complete ===")
    print(f"  Status: {result.status.value}")
    print(f"  Test Passed: {result.test_passed}")
    print(f"  Duration: {result.duration_ms}ms")

    sys.exit(0 if result.test_passed else 1)


# ============================================================
# skill
# ============================================================

def cmd_skill(args: argparse.Namespace, config: Config) -> None:
    """Skill registry commands."""
    from ..skills import SkillRegistry

    registry = SkillRegistry()

    sub = getattr(args, "skill_command", "list")

    if sub == "list":
        skills = registry.list_skills()
        print(f"=== Skills ({len(skills)}) ===")
        for s in skills:
            print(f"  - {s['name']}: {s['description'][:80]}")
            print(f"    triggers: {', '.join(s['triggers'][:3])}")
            print(f"    workflow: {' -> '.join(s['workflow'])}")
            print()

    elif sub == "show":
        skill_name = getattr(args, "skill_name", "")
        skill = registry.get_skill(skill_name)
        if not skill:
            print(f"Skill not found: {skill_name}", file=sys.stderr)
            sys.exit(1)
        print(f"=== Skill: {skill.name} ===")
        print(f"  Description: {skill.description}")
        print(f"  Triggers: {skill.triggers}")
        print(f"  Tech Stack: {skill.tech_stack}")
        print(f"  Tools: {skill.tools}")
        print(f"  Workflow: {' -> '.join(skill.workflow)}")
        print(f"  Constraints: {skill.constraints}")

    elif sub == "stats":
        from ..skills.skill_stats import SkillStats
        stats = SkillStats()
        print("=== Skill Stats ===")
        for name, data in stats.get_all_stats().items():
            print(f"  {name}: {data.get('successes', 0)}/{data.get('uses', 0)} "
                  f"({data.get('success_rate', 0):.0%})")

    sys.exit(0)


# ============================================================
# mcp
# ============================================================

def cmd_mcp(args: argparse.Namespace, config: Config) -> None:
    """MCP integration commands."""
    from ..trace.logger import TraceLogger
    from ..mcp import MCPClient
    import tempfile

    tmp = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False)
    trace = TraceLogger(Path(tmp.name))
    client = MCPClient(trace)

    sub = getattr(args, "mcp_command", "list")

    if sub == "list":
        servers = client.initialize()
        print(f"=== MCP Servers ({len(servers)}) ===")
        for s in servers:
            print(f"  - {s}")
        print()
        print("Use 'mcp tools' to list available tools.")

    elif sub == "tools":
        tools = client.list_tools()
        print(f"=== MCP Tools ({len(tools)}) ===")
        for t in tools:
            print(f"  - {t['name']}: {t['description']}")

    elif sub == "call":
        tool_name = getattr(args, "tool_name", "")
        tool_args: dict[str, Any] = {}
        if hasattr(args, "repo") and args.repo:
            tool_args["repo"] = args.repo
        if hasattr(args, "query") and args.query:
            tool_args["query"] = args.query
        if hasattr(args, "task_id") and getattr(args, "task_id", None):
            tool_args["task_id"] = args.task_id
        result = client.call_tool(tool_name, tool_args)
        print(f"=== MCP Call: {tool_name} ===")
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

    import os
    try:
        os.unlink(tmp.name)
    except Exception:
        pass

    sys.exit(0)


# ============================================================
# task
# ============================================================

def cmd_task(args: argparse.Namespace, config: Config) -> None:
    """Async task queue commands."""
    from ..async_engine import TaskQueue, Worker, CheckpointManager, CancellationManager
    from ..trace.logger import TraceLogger
    import uuid, tempfile

    queue = TaskQueue()

    sub = getattr(args, "task_command", "list")

    if sub == "submit":
        task_id = f"task_{uuid.uuid4().hex[:12]}"
        entry = queue.submit_task(
            task_id=task_id,
            repo=args.repo,
            task_prompt=args.task_prompt,
            test_command=args.test_command,
        )
        print(f"Task submitted: {task_id}")
        print(f"  Repo: {args.repo}")
        print(f"  Task: {args.task_prompt}")

    elif sub == "status":
        task = queue.get_task(args.task_id)
        if not task:
            print(f"Task not found: {args.task_id}")
            sys.exit(1)
        print(f"Task: {task['task_id']}")
        print(f"  Status: {task['status']}")
        print(f"  Submitted: {task.get('submitted_at')}")
        if task.get("started_at"):
            print(f"  Started: {task['started_at']}")
        if task.get("finished_at"):
            print(f"  Finished: {task['finished_at']}")

    elif sub == "logs":
        logs_file = config.runs_dir / args.task_id / "trace.jsonl"
        if logs_file.exists():
            tmp = TraceLogger(logs_file)
            stats = tmp.get_stats()
            print(f"Task: {args.task_id}")
            print(f"  Events: {stats.get('total_events', 0)}")
            print(f"  Tool Calls: {stats.get('tool_calls', 0)}")
            print(f"  Errors: {stats.get('errors', 0)}")
        else:
            print(f"No logs found for task: {args.task_id}")

    elif sub == "resume":
        cm = CheckpointManager()
        checkpoint = cm.load_checkpoint(args.task_id)
        if not checkpoint:
            print(f"No checkpoint found for: {args.task_id}")
            sys.exit(1)
        print(f"Checkpoint loaded: {args.task_id}")
        print(f"  Phase: {checkpoint.get('phase')}")
        print(f"  Round: {checkpoint.get('round')}")

    elif sub == "cancel":
        cancelled = queue.cancel_task(args.task_id)
        print(f"Task {'cancelled' if cancelled else 'not found'}: {args.task_id}")

    elif sub == "list":
        tasks = queue.list_tasks()
        print(f"=== Task Queue ({len(tasks)}) ===")
        for t in tasks:
            print(f"  [{t['status']}] {t['task_id']}: {t.get('task_prompt', '')[:60]}")

    sys.exit(0)


# ============================================================
# trace
# ============================================================

def cmd_trace(args: argparse.Namespace, config: Config) -> None:
    """Trace replay command."""
    sub = getattr(args, "trace_command", "replay")

    if sub == "replay":
        task_id = getattr(args, "task_id", "")
        trace_file = config.runs_dir / task_id / "trace.jsonl"

        if not trace_file.exists():
            print(f"Trace not found: {trace_file}")
            sys.exit(1)

        from ..trace.logger import TraceLogger
        logger = TraceLogger(trace_file)
        entries = logger.read_all()

        print(f"=== Trace Replay: {task_id} ===")
        print(f"Total events: {len(entries)}\n")

        for entry in entries:
            step = entry.get("step_index", "?")
            event = entry.get("event_type", "?")
            tool = entry.get("tool_name", "")
            success = entry.get("success", "")
            status = "OK" if success else ("FAIL" if success is False else "")

            line = f"  [{step}] {event}"
            if tool:
                line += f" tool={tool}"
            if status:
                line += f" [{status}]"
            # Show summary if available
            summary = entry.get("observation_summary") or entry.get("output_summary") or entry.get("summary")
            if summary and isinstance(summary, str):
                line += f" | {summary[:120]}"
            print(line)

    sys.exit(0)
