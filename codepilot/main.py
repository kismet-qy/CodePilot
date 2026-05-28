"""
CodePilot CLI - main entry point. v0.2

Commands:
  doctor      - Run diagnostic checks on all components
  run         - Execute a single task on a repository
  eval        - Run a benchmark evaluation
  experiment  - Run multi-strategy experiment
  real-smoke  - Run a minimal real LLM task to verify API connectivity
  skill       - List/show/stats for skills
  mcp         - MCP server/tool listing and calling
  task        - Async task queue management
  trace       - Trace replay

Usage:
  MOCK_LLM=true python -m codepilot.main doctor

  MOCK_LLM=true python -m codepilot.main run \\
    --repo ./examples/buggy_calculator \\
    --task "Fix divide bug" \\
    --test "pytest" \\
    --mode react

  MOCK_LLM=true python -m codepilot.main experiment \\
    --benchmark ./benchmarks/tasks.json \\
    --strategies naive,react,react_skill,multi_agent
"""

from __future__ import annotations

import argparse
import sys

from .config import Config
from .cli.commands import (
    cmd_doctor, cmd_run, cmd_eval, cmd_experiment, cmd_real_experiment,
    cmd_real_smoke, cmd_skill, cmd_mcp, cmd_task, cmd_trace,
)


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="codepilot",
        description="CodePilot v0.2 - AI coding agent harness framework",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # --- doctor ---
    subparsers.add_parser("doctor", help="Run diagnostic checks")

    # --- run ---
    run_parser = subparsers.add_parser("run", help="Execute a single task")
    run_parser.add_argument("--repo", required=True, help="Path to the repository")
    run_parser.add_argument("--task", required=True, help="Task description")
    run_parser.add_argument("--test", default="pytest", help="Test command to verify fix")
    run_parser.add_argument("--mode", default="naive",
                          choices=["naive", "react", "react-skill", "multi-agent"],
                          help="Execution mode")
    run_parser.add_argument("--isolate", action="store_true", help="Force isolated workspace even for non-examples repos")
    run_parser.add_argument("--model", help="LLM model name")
    run_parser.add_argument("--base-url", help="LLM API base URL")
    run_parser.add_argument("--api-key", help="LLM API key")

    # --- eval ---
    eval_parser = subparsers.add_parser("eval", help="Run benchmark evaluation")
    eval_parser.add_argument("--benchmark", required=True, help="Path to benchmark JSON")
    eval_parser.add_argument("--model", help="LLM model name")
    eval_parser.add_argument("--base-url", help="LLM API base URL")
    eval_parser.add_argument("--api-key", help="LLM API key")
    eval_parser.add_argument("--concurrency", type=int, default=1, help="Concurrent task limit")

    # --- experiment ---
    exp_parser = subparsers.add_parser("experiment", help="Run multi-strategy experiment")
    exp_parser.add_argument("--benchmark", required=True, help="Path to benchmark JSON")
    exp_parser.add_argument("--strategies", default="naive,react,react_skill,multi_agent",
                          help="Comma-separated strategies")

    # --- real-smoke ---
    smoke_parser = subparsers.add_parser("real-smoke", help="Run a minimal real LLM smoke test")
    smoke_parser.add_argument("--repo", required=True, help="Path to the repository")
    smoke_parser.add_argument("--task", required=True, help="Task description")
    smoke_parser.add_argument("--test", default="pytest", help="Test command")
    smoke_parser.add_argument("--mode", default="react", help="Execution mode", choices=["naive", "react"])
    smoke_parser.add_argument("--model", help="LLM model name")
    smoke_parser.add_argument("--base-url", help="LLM API base URL")
    smoke_parser.add_argument("--api-key", help="LLM API key")

    # --- real-experiment ---
    rexp_parser = subparsers.add_parser("real-experiment", help="Run small-scale real LLM experiment")
    rexp_parser.add_argument("--tasks", default="buggy_string_utils,buggy_config,buggy_json_parser",
                           help="Comma-separated task names")
    rexp_parser.add_argument("--strategies", default="react,react_skill",
                           help="Comma-separated strategies")
    rexp_parser.add_argument("--model", help="LLM model name")
    rexp_parser.add_argument("--base-url", help="LLM API base URL")
    rexp_parser.add_argument("--api-key", help="LLM API key")

    # --- skill ---
    skill_parser = subparsers.add_parser("skill", help="Skill registry commands")
    skill_subs = skill_parser.add_subparsers(dest="skill_command")
    skill_subs.add_parser("list", help="List all skills")
    skill_show = skill_subs.add_parser("show", help="Show skill details")
    skill_show.add_argument("skill_name", help="Name of the skill")
    skill_subs.add_parser("stats", help="Show skill statistics")

    # --- mcp ---
    mcp_parser = subparsers.add_parser("mcp", help="MCP integration commands")
    mcp_subs = mcp_parser.add_subparsers(dest="mcp_command")
    mcp_subs.add_parser("list", help="List MCP servers")
    mcp_subs.add_parser("tools", help="List MCP tools")
    mcp_call = mcp_subs.add_parser("call", help="Call an MCP tool")
    mcp_call.add_argument("tool_name", help="MCP tool name (e.g., skill.list)")
    mcp_call.add_argument("--repo", help="Repository path (for tools that need it)")
    mcp_call.add_argument("--query", help="Search query (for memory.search_cases)")
    mcp_call.add_argument("--task-id", help="Task ID (for trace.read)")

    # --- task ---
    task_parser = subparsers.add_parser("task", help="Async task queue commands")
    task_subs = task_parser.add_subparsers(dest="task_command")
    task_submit = task_subs.add_parser("submit", help="Submit a task")
    task_submit.add_argument("--repo", required=True)
    task_submit.add_argument("--task", required=True, dest="task_prompt")
    task_submit.add_argument("--test", default="pytest", dest="test_command")
    task_status = task_subs.add_parser("status", help="Check task status")
    task_status.add_argument("task_id")
    task_logs = task_subs.add_parser("logs", help="Get task logs")
    task_logs.add_argument("task_id")
    task_resume = task_subs.add_parser("resume", help="Resume a paused task")
    task_resume.add_argument("task_id")
    task_cancel = task_subs.add_parser("cancel", help="Cancel a task")
    task_cancel.add_argument("task_id")
    task_subs.add_parser("list", help="List all tasks")

    # --- trace ---
    trace_parser = subparsers.add_parser("trace", help="Trace commands")
    trace_subs = trace_parser.add_subparsers(dest="trace_command")
    trace_replay = trace_subs.add_parser("replay", help="Replay task trace")
    trace_replay.add_argument("--task-id", required=True, help="Task ID to replay")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    config = Config.from_env()

    if args.command == "doctor":
        cmd_doctor(args, config)
    elif args.command == "run":
        cmd_run(args, config)
    elif args.command == "eval":
        cmd_eval(args, config)
    elif args.command == "experiment":
        cmd_experiment(args, config)
    elif args.command == "real-smoke":
        cmd_real_smoke(args, config)
    elif args.command == "real-experiment":
        cmd_real_experiment(args, config)
    elif args.command == "skill":
        cmd_skill(args, config)
    elif args.command == "mcp":
        cmd_mcp(args, config)
    elif args.command == "task":
        cmd_task(args, config)
    elif args.command == "trace":
        cmd_trace(args, config)


if __name__ == "__main__":
    main()
