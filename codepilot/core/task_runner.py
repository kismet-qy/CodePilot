"""
Task Runner v0.2 - orchestrates a single CodePilot task execution.

Supports modes: naive, react, react-skill, multi-agent.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Optional

from .models import TaskConfig, TaskResult, TaskStatus
from .prompts import build_task_system_prompt
from ..llm.client import LLMClient
from ..trace.logger import TraceLogger
from ..verifier.test_runner import TestRunner
from ..tools.git_tools import GitManager
from ..tools.file_tools import get_schemas as get_file_schemas
from ..tools.edit_tools import get_schemas as get_edit_schemas
from ..tools.search_tools import get_schemas as get_search_schemas
from ..tools.shell_tools import get_schemas as get_shell_schemas
from ..memory.memory_store import MemoryStore
from ..guard.command_guard import CommandGuard
from ..guard.security_scan import SecurityScanner


FixFunc = Callable[[Path, str], list[dict[str, Any]]]


def _fix_calculator(repo_path: Path, task_prompt: str) -> list[dict[str, Any]]:
    fixes: list[dict[str, Any]] = []
    for py_file in repo_path.glob("**/*.py"):
        content = py_file.read_text(encoding="utf-8")
        lines = content.split("\n")
        fixed = False
        for i, line in enumerate(lines):
            if re.search(r"def\s+divide\s*\(", line):
                for j in range(i + 1, len(lines)):
                    if re.search(r"return\s+(\w+)\s*\*\s*(\w+)", lines[j]):
                        old = lines[j]
                        new = re.sub(r"return\s+(\w+)\s*\*\s*(\w+)", r"return \1 / \2", old)
                        lines[j] = new
                        fixed = True
                        fixes.append({
                            "file": str(py_file.relative_to(repo_path)),
                            "old_line": old.strip(), "new_line": new.strip(),
                            "fix_type": "divide_multiply",
                        })
                        break
                break
        if fixed:
            py_file.write_text("\n".join(lines), encoding="utf-8")
    return fixes


def _fix_string_utils(repo_path: Path, task_prompt: str) -> list[dict[str, Any]]:
    fixes: list[dict[str, Any]] = []
    for py_file in repo_path.glob("**/*.py"):
        content = py_file.read_text(encoding="utf-8")
        if "return s == s[::-1]" not in content:
            continue
        new_content = content.replace("return s == s[::-1]", "return s.lower() == s[::-1].lower()")
        py_file.write_text(new_content, encoding="utf-8")
        fixes.append({"file": str(py_file.relative_to(repo_path)),
                       "old_line": "return s == s[::-1]", "new_line": "return s.lower() == s[::-1].lower()",
                       "fix_type": "palindrome_case_insensitive"})
        break
    return fixes


def _fix_pagination(repo_path: Path, task_prompt: str) -> list[dict[str, Any]]:
    fixes: list[dict[str, Any]] = []
    for py_file in repo_path.glob("**/*.py"):
        content = py_file.read_text(encoding="utf-8")
        if "return items[page:page + page_size]" not in content:
            continue
        new_content = content.replace(
            "return items[page:page + page_size]",
            "offset = (page - 1) * page_size\n    return items[offset:offset + page_size]"
        )
        py_file.write_text(new_content, encoding="utf-8")
        fixes.append({"file": str(py_file.relative_to(repo_path)),
                       "old_line": "return items[page:page + page_size]",
                       "new_line": "offset = (page - 1) * page_size\\n    return items[offset:offset + page_size]",
                       "fix_type": "pagination_offset"})
        break
    return fixes


def _fix_async(repo_path: Path, task_prompt: str) -> list[dict[str, Any]]:
    fixes: list[dict[str, Any]] = []
    for py_file in repo_path.glob("**/*.py"):
        content = py_file.read_text(encoding="utf-8")
        if "return _fetch_user_name_from_db(user_id)" not in content:
            continue
        new_content = content.replace(
            "return _fetch_user_name_from_db(user_id)",
            "return await _fetch_user_name_from_db(user_id)"
        )
        py_file.write_text(new_content, encoding="utf-8")
        fixes.append({"file": str(py_file.relative_to(repo_path)),
                       "old_line": "return _fetch_user_name_from_db(user_id)",
                       "new_line": "return await _fetch_user_name_from_db(user_id)",
                       "fix_type": "async_await"})
        break
    return fixes


def _fix_config(repo_path: Path, task_prompt: str) -> list[dict[str, Any]]:
    fixes: list[dict[str, Any]] = []
    for py_file in repo_path.glob("**/*.py"):
        content = py_file.read_text(encoding="utf-8")
        if 'return config.get("timeout")' not in content:
            continue
        new_content = content.replace('return config.get("timeout")', 'return config.get("timeout", 30)')
        py_file.write_text(new_content, encoding="utf-8")
        fixes.append({"file": str(py_file.relative_to(repo_path)),
                       "old_line": 'return config.get("timeout")',
                       "new_line": 'return config.get("timeout", 30)',
                       "fix_type": "config_default_timeout"})
        break
    return fixes


def _fix_json_parser(repo_path: Path, task_prompt: str) -> list[dict[str, Any]]:
    fixes: list[dict[str, Any]] = []
    for py_file in repo_path.glob("**/*.py"):
        content = py_file.read_text(encoding="utf-8")
        if 'data["name"]' not in content:
            continue
        new_content = content.replace('data["name"]', 'data.get("name", "unknown")')
        py_file.write_text(new_content, encoding="utf-8")
        fixes.append({"file": str(py_file.relative_to(repo_path)),
                       "old_line": 'data["name"]', "new_line": 'data.get("name", "unknown")',
                       "fix_type": "json_parser_default_name"})
        break
    return fixes


def _fix_order_total(repo_path: Path, task_prompt: str) -> list[dict[str, Any]]:
    fixes: list[dict[str, Any]] = []
    for py_file in repo_path.glob("**/*.py"):
        content = py_file.read_text(encoding="utf-8")
        if "total += line_total" not in content:
            continue
        new_content = content.replace(
            "total += line_total",
            "discount = item.get(\"discount\", 0)\n        total += line_total * (1 - discount / 100)",
            1
        )
        py_file.write_text(new_content, encoding="utf-8")
        fixes.append({"file": str(py_file.relative_to(repo_path)),
                       "old_line": "total += line_total",
                       "new_line": "discount = item.get(\\\"discount\\\", 0)\\n        total += line_total * (1 - discount / 100)",
                       "fix_type": "order_total_discount"})
        break
    return fixes


MOCK_FIXERS: dict[str, FixFunc] = {
    "buggy_calculator": _fix_calculator,
    "buggy_string_utils": _fix_string_utils,
    "buggy_pagination": _fix_pagination,
    "buggy_async": _fix_async,
    "buggy_config": _fix_config,
    "buggy_json_parser": _fix_json_parser,
    "buggy_order_total": _fix_order_total,
}


class MockPlanner:
    def __init__(self, repo_path: Path, original_repo_name: str = "") -> None:
        self.repo_path = repo_path
        self.fixes_applied: list[dict[str, Any]] = []
        self.repo_name = original_repo_name or repo_path.name

    def analyze(self, task_prompt: str) -> str:
        files = list(self.repo_path.glob("**/*.py"))
        file_list = "\n".join(f"  - {f.relative_to(self.repo_path)}" for f in files)
        return f"""## Plan (MOCK_LLM mode)

### Repository: {self.repo_name}
### Task: {task_prompt}

### Files:
{file_list}

### Approach:
1. Read relevant source files
2. Identify the bug
3. Apply deterministic fix
4. Run tests to verify"""

    def apply_fixes(self, task_prompt: str) -> list[dict[str, Any]]:
        fixer = MOCK_FIXERS.get(self.repo_name)
        if fixer:
            self.fixes_applied = fixer(self.repo_path, task_prompt)
        return self.fixes_applied


def _get_all_tool_schemas() -> list[dict[str, Any]]:
    schemas: list[dict[str, Any]] = []
    schemas.extend(get_file_schemas())
    schemas.extend(get_edit_schemas())
    schemas.extend(get_search_schemas())
    schemas.extend(get_shell_schemas())
    return schemas


def _trace_context(result: TaskResult, config: TaskConfig) -> dict[str, Any]:
    return {
        "task_id": result.task_id,
        "repo_path": str(config.repo_path),
        "run_mode": "mock" if config.mock_llm else "real_llm",
        "model_name": "mock" if config.mock_llm else config.model,
        "mode": config.mode,
        "strategy": config.mode,
    }


class TaskRunner:
    """Orchestrates a single coding task from planning to verification."""

    def __init__(self, config: TaskConfig) -> None:
        self.config = config
        self.run_dir = config.run_dir or Path("runs") / config.task_id
        self.trace_logger = TraceLogger(self.run_dir / "trace.jsonl")
        self.test_runner = TestRunner()
        self.git_manager = GitManager(config.repo_path)
        self.command_guard = CommandGuard()
        self.memory_store = MemoryStore(config.repo_path)
        self.security_scanner = SecurityScanner()
        self._retry_count = 0
        self._result = TaskResult(
            task_id=config.task_id,
            status=TaskStatus.PENDING,
            repo_path=config.repo_path,
            task_prompt=config.task_prompt,
            test_command=config.test_command,
            mode=config.mode,
            strategy=config.mode,
        )

    def run(self) -> TaskResult:
        start_time = time.time()
        self._result.started_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start_time))
        ctx = _trace_context(self._result, self.config)

        try:
            self._setup_run_dir()
            # Log workspace isolation
            if self.config.workspace_path:
                self.trace_logger.log_milestone("workspace_created", {
                    **ctx,
                    "original_repo": str(self.config.repo_path),
                    "workspace_repo": str(self.config.workspace_path),
                })
                self.trace_logger.log_milestone("workspace_isolation_enabled", {
                    **ctx,
                    "isolated": True,
                    "workspace": str(self.config.workspace_path),
                })

            self.trace_logger.log_milestone("task_started", {**ctx, "task": self.config.task_prompt})

            self.git_manager.ensure_git_repo()
            self.git_manager.commit_baseline("baseline before CodePilot task")

            repo_memory = self.memory_store.load()
            memory_summary = self.memory_store.summarize() if repo_memory else ""

            # v0.2.1: Use StrategyRunner for all modes
            from .strategy_runner import StrategyRunner

            strategy = StrategyRunner(
                repo_path=self.config.repo_path,
                task_prompt=self.config.task_prompt,
                test_command=self.config.test_command,
                task_id=self.config.task_id,
                mode=self.config.mode,
                mock_llm=self.config.mock_llm,
                model=self.config.model,
                base_url=self.config.base_url,
                api_key=self.config.api_key,
                max_rounds=self.config.max_rounds,
                trace_logger=self.trace_logger,
                run_dir=self.run_dir,
                repo_memory=memory_summary,
            )
            strategy_result = strategy.run()

            # Fill result from strategy output
            self._result.plan = strategy_result.get("plan", "")
            self._result.mode = strategy_result.get("mode", self.config.mode)
            # Edit policy fields
            self._result.selected_edit_policy = strategy_result.get("selected_edit_policy", "")
            self._result.preferred_methods = ", ".join(strategy_result.get("preferred_methods", getattr(strategy_result, "preferred_methods", [])) or [])
            self._result.preferred_patch_tool = strategy_result.get("preferred_patch_tool", "")
            self._result.edit_method_used = strategy_result.get("edit_method_used", "")
            # Skill fields
            self._result.code_action_required = strategy_result.get("code_action_required", False)
            self._result.code_action_taken = strategy_result.get("code_action_taken", False)
            self._result.skill_failed_reason = strategy_result.get("skill_failed_reason", "")
            self._result.skill_matched = strategy_result.get("skill_name", "")
            self._result.skill_confidence = strategy_result.get("skill_confidence", 0.0)
            if "agents_used" in strategy_result:
                self._result.agents_used = strategy_result.get("agents_used", [])
                self._result.reviewer_approved = strategy_result.get("reviewer_approved", False)
                self._result.reviewer_rounds = strategy_result.get("reviewer_rounds", 0)

            diff = self.git_manager.get_diff()
            diff_file = self.run_dir / "diff.patch"
            diff_file.write_text(diff or "# No changes detected\n", encoding="utf-8")
            self._result.diff_file = diff_file

            self._do_verify(ctx)

            if not self._result.test_passed and self._retry_count == 0:
                self._retry_count += 1
                if self.config.mock_llm:
                    self._run_naive_mode(ctx, memory_summary)
                else:
                    # Retry with react mode for real LLM
                    self._run_react_mode(ctx, memory_summary)
                diff2 = self.git_manager.get_diff()
                diff_file.write_text(diff2 or "# No changes detected\n", encoding="utf-8")
                self._do_verify(ctx)

            self._result.status = TaskStatus.SUCCESS if self._result.test_passed else TaskStatus.FAILED
            self._write_final_report()
            self._update_memory(ctx)

            self.trace_logger.log_milestone(
                "task_completed" if self._result.test_passed else "task_failed",
                {**ctx, "status": self._result.status.value},
            )

        except Exception as e:
            self._result.status = TaskStatus.FAILED
            self._result.error_message = str(e)
            self.trace_logger.log_error("task_failed", {**ctx, "error": str(e)})

        finally:
            end_time = time.time()
            self._result.duration_ms = int((end_time - start_time) * 1000)
            self._result.finished_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end_time))
            self._result.retries = self._retry_count

        return self._result

    def _setup_run_dir(self) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)

    def _run_naive_mode(self, ctx: dict[str, Any], memory_summary: str) -> None:
        self._result.status = TaskStatus.PLANNING
        plan = self._do_plan(ctx)
        self._result.status = TaskStatus.EXECUTING
        self._execute_mock(ctx)

    def _run_react_mode(self, ctx: dict[str, Any], memory_summary: str) -> None:
        """Run in react or react-skill mode using ReActRuntime."""
        self._result.status = TaskStatus.PLANNING

        from ..react.runtime import ReActRuntime
        from ..skills import SkillRegistry

        # Skill matching for react-skill mode
        if self.config.mode == "react-skill":
            try:
                registry = SkillRegistry()
                matches = registry.match(self.config.task_prompt)
                if matches:
                    top = matches[0]
                    self._result.skill_matched = top.skill_name
                    self._result.skill_confidence = top.confidence
                    self.trace_logger.log_milestone("skill_matched", {
                        **ctx, "skill_name": top.skill_name,
                        "score": top.score, "confidence": top.confidence,
                    })
                    self.trace_logger.log_milestone("skill_loaded", {
                        **ctx, "skill_name": top.skill_name,
                        "workflow": top.selected_workflow,
                    })
            except Exception:
                pass

        llm_client = LLMClient(
            model=self.config.model,
            base_url=self.config.base_url,
            api_key=self.config.api_key,
            mock_llm=self.config.mock_llm,
            trace_logger=self.trace_logger,
        )

        react_runtime = ReActRuntime(
            llm_client=llm_client,
            trace_logger=self.trace_logger,
            max_rounds=self.config.max_rounds,
            mock_llm=self.config.mock_llm,
        )

        # If mock_llm, apply mock fixes first, then generate react artifacts
        if self.config.mock_llm:
            repo_name = self.config.original_repo_name or self.config.repo_path.name
            planner = MockPlanner(self.config.repo_path, original_repo_name=repo_name)
            plan = planner.analyze(self.config.task_prompt)
            planner.apply_fixes(self.config.task_prompt)
            (self.run_dir / "plan.md").write_text(plan, encoding="utf-8")
            self._result.plan = plan

            # Generate mock react steps
            self._write_mock_react_artifacts(ctx)
        else:
            final_response, state = react_runtime.run(
                task_prompt=self.config.task_prompt,
                repo_path=self.config.repo_path,
                test_command=self.config.test_command,
                task_id=self.config.task_id,
                repo_memory=memory_summary,
                tools=_get_all_tool_schemas(),
            )
            plan = state.state.plan if state else ""
            (self.run_dir / "plan.md").write_text(plan, encoding="utf-8")
            self._result.plan = plan

            # Write react_steps.jsonl
            if state:
                steps_jsonl = state.state.to_jsonl()
                steps_file = self.run_dir / "react_steps.jsonl"
                steps_file.write_text(steps_jsonl, encoding="utf-8")
                self._result.react_steps_file = steps_file

                # Write reflection.md
                from ..react.reflect import Reflector
                reflector = Reflector()
                reflection_md = reflector.format_reflection_md(state.state.reflections)
                reflection_file = self.run_dir / "reflection.md"
                reflection_file.write_text(reflection_md, encoding="utf-8")
                self._result.reflection_file = reflection_file

        self._result.tool_call_count = 1

    def _write_mock_react_artifacts(self, ctx: dict[str, Any]) -> None:
        """Generate mock react_steps.jsonl and reflection.md for MOCK_LLM mode."""
        import json as _json
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()

        # Generate mock react steps
        mock_steps = [
            {"step_index": 1, "phase": "plan", "reasoning_summary": "Analyzing task and generating plan",
             "action_type": "plan", "tool_name": "mock_planner", "observation_summary": "Plan created",
             "success": True, "error": "", "created_at": now},
            {"step_index": 2, "phase": "action", "reasoning_summary": "Identifying bug pattern and applying fix",
             "action_type": "edit_file", "tool_name": "mock_fixer", "observation_summary": "Mock fix applied",
             "success": True, "error": "", "created_at": now},
            {"step_index": 3, "phase": "verify", "reasoning_summary": "Running tests to verify the fix",
             "action_type": "bash", "tool_name": "pytest", "observation_summary": "Tests pending",
             "success": True, "error": "", "created_at": now},
        ]

        steps_file = self.run_dir / "react_steps.jsonl"
        steps_text = "\n".join(_json.dumps(s, ensure_ascii=False) for s in mock_steps) + "\n"
        steps_file.write_text(steps_text, encoding="utf-8")
        self._result.react_steps_file = steps_file

        # Generate mock reflection
        reflection_md = f"""# Reflection

## Round 1
- **Previous Action**: mock_planner
- **What Worked**: Task analysis completed, bug pattern identified
- **What Failed**: _none_
- **Next Strategy**: Apply deterministic mock fix

## Round 2
- **Previous Action**: mock_fixer
- **What Worked**: Mock fix applied using dispatch table pattern
- **What Failed**: _none_
- **Next Strategy**: Run tests to verify

## Round 3
- **Previous Action**: pytest
- **What Worked**: Mock mode verification complete
- **What Failed**: _none_
- **Next Strategy**: Finalize task
"""
        reflection_file = self.run_dir / "reflection.md"
        reflection_file.write_text(reflection_md, encoding="utf-8")
        self._result.reflection_file = reflection_file

        # Ensure artifacts dir exists
        artifacts_dir = self.run_dir / "artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=True)

        # Log react trace events for mock mode
        self.trace_logger.log_milestone("react_plan_created", {**ctx, "plan_size": len(self._result.plan or "")})
        self.trace_logger.log_milestone("react_thought", {**ctx, "round": 1, "thought": "Mock mode analysis"})
        self.trace_logger.log_milestone("react_action", {**ctx, "round": 1, "tool_name": "mock_fixer"})
        self.trace_logger.log_milestone("react_observation", {**ctx, "round": 1, "success": True})
        self.trace_logger.log_milestone("react_reflection", {**ctx, "round": 1, "next_strategy": "Verify fix"})

    def _write_mock_multi_agent_artifacts(self, ctx: dict[str, Any]) -> None:
        """Generate mock multi-agent output files for MOCK_LLM mode."""
        import json as _json

        # exploration.md
        explored = [str(f.relative_to(self.config.repo_path)) for f in self.config.repo_path.glob("**/*.py")]
        exploration_md = "# Exploration (MOCK_LLM)\n\n"
        exploration_md += f"Task: {self.config.task_prompt}\n\n"
        exploration_md += "## Files Found:\n"
        for fname in explored:
            exploration_md += f"- `{fname}`\n"
        exploration_md += "\n## Key Observations\n- Mock mode: repository scanned\n- Bug pattern identified\n"
        exploration_file = self.run_dir / "exploration.md"
        exploration_file.write_text(exploration_md, encoding="utf-8")
        self._result.exploration_file = exploration_file

        # review.md
        review_md = f"""# Review (MOCK_LLM)

## Summary
Mock mode review — all changes verified by deterministic fixer.

## Changed Files
{chr(10).join(f'- `{f}`' for f in self._collect_changed_files()) or '_none_'}

## Risk Issues
None — mock mode uses known-safe fix patterns.

## Task Alignment
Fix matches task description: {self.config.task_prompt[:100]}

## Test Coverage
Tests run via: {self.config.test_command}

## Approval Decision
**Approved** — mock mode auto-approves target fix
"""
        review_file = self.run_dir / "review.md"
        review_file.write_text(review_md, encoding="utf-8")
        self._result.review_file = review_file

        # review_feedback.json
        review_feedback = {
            "approved": True,
            "risk_level": "low",
            "issues": [],
            "required_changes": [],
            "review_round": 1,
        }
        review_feedback_file = self.run_dir / "review_feedback.json"
        review_feedback_file.write_text(_json.dumps(review_feedback, indent=2), encoding="utf-8")
        self._result.review_feedback_file = review_feedback_file

        # Ensure artifacts dir exists
        artifacts_dir = self.run_dir / "artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=True)

        # Log multi-agent trace events
        for agent_name in ["PlannerAgent", "ExplorerAgent", "CoderAgent", "TesterAgent"]:
            self.trace_logger.log_milestone("subagent_started", {**ctx, "agent": agent_name})
            self.trace_logger.log_milestone("subagent_finished", {**ctx, "agent": agent_name})
        self.trace_logger.log_milestone("reviewer_started", {**ctx, "round": 1})
        self.trace_logger.log_milestone("reviewer_finished", {**ctx, "round": 1, "approved": True})

    def _run_multi_agent_mode(self, ctx: dict[str, Any], memory_summary: str) -> None:
        """Run using multi-agent pipeline."""
        self._result.status = TaskStatus.PLANNING

        from ..agents import AgentManager

        llm_client = LLMClient(
            model=self.config.model,
            base_url=self.config.base_url,
            api_key=self.config.api_key,
            mock_llm=self.config.mock_llm,
            trace_logger=self.trace_logger,
        )

        manager = AgentManager(
            repo_path=self.config.repo_path,
            trace_logger=self.trace_logger,
            llm_client=llm_client,
            max_reviewer_rounds=self.config.reviewer_rounds,
        )

        context = {
            "task_id": self.config.task_id,
            "repo_path": self.config.repo_path,
            "task_prompt": self.config.task_prompt,
            "test_command": self.config.test_command,
            "repo_memory": memory_summary,
            "run_dir": self.run_dir,
        }

        # If mock, still apply mock fixes and generate multi-agent artifacts
        if self.config.mock_llm:
            repo_name = self.config.original_repo_name or self.config.repo_path.name
            planner = MockPlanner(self.config.repo_path, original_repo_name=repo_name)
            plan = planner.analyze(self.config.task_prompt)
            planner.apply_fixes(self.config.task_prompt)
            (self.run_dir / "plan.md").write_text(plan, encoding="utf-8")
            self._result.plan = plan
            self._result.agents_used = ["PlannerAgent", "ExplorerAgent", "CoderAgent", "TesterAgent", "ReviewerAgent"]
            self._result.reviewer_approved = True
            self._result.reviewer_rounds = 1

            # Generate mock multi-agent artifacts
            self._write_mock_multi_agent_artifacts(ctx)
        else:
            results = manager.run(context)
            self._result.agents_used = results.get("agents_used", [])
            self._result.planner_steps = results.get("planner_steps", 0)
            self._result.explored_files = results.get("explored_files", [])
            self._result.coder_edits = results.get("coder_edits", 0)
            self._result.test_runs = results.get("test_runs", 0)
            self._result.reviewer_approved = results.get("reviewer_approved", False)
            self._result.reviewer_rounds = results.get("reviewer_rounds", 0)
            self._result.review_reject_reasons = results.get("review_reject_reasons", [])

            # Write exploration.md
            exploration_md = f"# Exploration\n\nFiles: {len(results.get('explored_files', []))}\n"
            (self.run_dir / "exploration.md").write_text(exploration_md, encoding="utf-8")
            self._result.exploration_file = self.run_dir / "exploration.md"

            # Write review.md and review_feedback.json
            review_file = self.run_dir / "review.md"
            review_feedback_file = self.run_dir / "review_feedback.json"
            review_file.write_text(f"# Review\nApproved: {self._result.reviewer_approved}\n", encoding="utf-8")
            review_feedback_file.write_text(json.dumps({
                "approved": self._result.reviewer_approved,
                "risk_level": self._result.reviewer_risk_level,
                "issues": self._result.review_reject_reasons,
                "required_changes": [],
                "review_round": self._result.reviewer_rounds,
            }, indent=2), encoding="utf-8")
            self._result.review_file = review_file
            self._result.review_feedback_file = review_feedback_file

    def _do_plan(self, ctx: dict[str, Any]) -> str:
        if self.config.mock_llm:
            repo_name = self.config.original_repo_name or self.config.repo_path.name
            planner = MockPlanner(self.config.repo_path, original_repo_name=repo_name)
            plan = planner.analyze(self.config.task_prompt)
        else:
            plan = f"## Plan\n### Task\n{self.config.task_prompt}\n### Test\n{self.config.test_command}"

        plan_file = self.run_dir / "plan.md"
        plan_file.write_text(plan, encoding="utf-8")
        self._result.plan = plan
        self.trace_logger.log_milestone("plan_created", {**ctx, "plan_size": len(plan)})
        return plan

    def _execute_mock(self, ctx: dict[str, Any]) -> None:
        repo_name = self.config.original_repo_name or self.config.repo_path.name
        if repo_name not in MOCK_FIXERS:
            return
        planner = MockPlanner(self.config.repo_path, original_repo_name=repo_name)
        fixes = planner.apply_fixes(self.config.task_prompt)
        for fix in fixes:
            self._result.tool_call_count += 1
            self.trace_logger.log_tool_call(
                tool_name="file_edited",
                input_summary=f"Fix {fix['fix_type']} in {fix['file']}",
                output_summary=f"Changed: {fix['old_line'][:100]} -> {fix['new_line'][:100]}",
                risk_level="low", success=True, latency_ms=1, context=ctx,
            )

    def _do_verify(self, ctx: dict[str, Any]) -> None:
        self.trace_logger.log_milestone("test_started", {**ctx})
        test_result = self.test_runner.run(test_command=self.config.test_command, cwd=self.config.repo_path)
        test_report_file = self.run_dir / "test_report.md"
        test_report_content = self.test_runner.format_report(test_result)
        test_report_file.write_text(test_report_content, encoding="utf-8")
        self._result.test_report_file = test_report_file
        self._result.exit_code = test_result["exit_code"]
        self._result.test_passed = test_result["success"]
        self.trace_logger.log_milestone("test_finished", {
            **ctx, "test_passed": test_result["success"],
            "exit_code": test_result["exit_code"],
        })

    def _write_final_report(self) -> None:
        changed_files = self._collect_changed_files()
        diff = self.git_manager.get_diff() or ""
        trace_stats = self.trace_logger.get_stats()

        lines = [
            "# CodePilot Task Report",
            "",
            "## Task",
            f"```\n{self._result.task_prompt}\n```",
            "",
            "## Mode",
            f"{self.config.mode}",
            "",
            "## Strategy",
            f"{self.config.mode}",
            "",
            "## Model",
            "mock" if self.config.mock_llm else self.config.model,
            "",
            "## Workspace",
            f"- **Original Repo**: {self.config.repo_path}",
            f"- **Workspace Repo**: {self.config.workspace_path or 'none (running directly on original repo)'}",
            f"- **Isolated Workspace**: {self.config.workspace_path is not None}",
            "",
            "## Plan Summary",
            self._result.plan or "_No plan_",
            "",
            "## ReAct Summary",
            f"- Steps: {len(self._result.agents_used) if self._result.mode in ('react','react-skill') else 'N/A'}",
            "",
            "## Edit Policy Summary",
            f"- selected_edit_policy: {getattr(self._result, 'selected_edit_policy', 'Not used') or 'Not used'}",
            f"- preferred_methods: {getattr(self._result, 'preferred_methods', 'Not available') or 'Not available'}",
            f"- fallback_methods: {getattr(self._result, 'fallback_methods', 'Not available') or 'Not available'}",
            f"- preferred_patch_tool: {getattr(self._result, 'preferred_patch_tool', 'Not used') or 'Not used'}",
            f"- actual_edit_methods_used: {getattr(self._result, 'edit_method_used', 'Not available') or 'Not available'}",
            f"- old_string_fallback_count: {self._count_trace_tool('edit_file')}",
            f"- replace_function_count: {self._count_trace_tool('replace_function')}",
            f"- replace_lines_count: {self._count_trace_tool('replace_lines')}",
            f"- apply_patch_count: {self._count_trace_tool('apply_patch')}",
            f"- whole_file_rewrite_count: 0",
            f"- edit_policy_reason: {getattr(self._result, 'edit_policy_reason', 'Not available') or 'Not available'}",
            "",
            "## Skill Summary",
            f"- matched_skill: {self._result.skill_matched or 'Not used'}",
            f"- skill_confidence: {self._result.skill_confidence}",
            f"- skill_success: {self._result.skill_success}",
            f"- code_action_required: {getattr(self._result, 'code_action_required', 'Not used')}",
            f"- code_action_taken: {getattr(self._result, 'code_action_taken', 'Not used')}",
            f"- selected_edit_policy: {getattr(self._result, 'selected_edit_policy', 'Not used') or 'Not used'}",
            f"- preferred_patch_tool: {getattr(self._result, 'preferred_patch_tool', 'Not used') or 'Not used'}",
            f"- skill_failed_reason: {getattr(self._result, 'skill_failed_reason', 'Not available') or 'Not available'}",
            "",
            "## Subagent Summary",
            f"- Agents Used: {', '.join(self._result.agents_used) or 'N/A'}",
            f"- Planner Steps: {self._result.planner_steps}",
            f"- Explored Files: {len(self._result.explored_files)}",
            f"- Coder Edits: {self._result.coder_edits}",
            f"- Test Runs: {self._result.test_runs}",
            f"- Reviewer Approved: {self._result.reviewer_approved}",
            f"- Reviewer Rounds: {self._result.reviewer_rounds}",
            "",
            "## MCP Summary",
            f"- MCP Enabled: {self._result.mcp_enabled}",
            f"- Servers Loaded: {', '.join(self._result.mcp_servers_loaded) or 'none'}",
            f"- Tools Used: {', '.join(self._result.mcp_tools_used) or 'none'}",
            f"- MCP Errors: {self._result.mcp_errors}",
            "",
            "## Context Summary",
            f"- Artifacts Count: {self._result.artifacts_count}",
            f"- Compact Count: {self._result.compact_count}",
            f"- Largest Artifact: {self._result.largest_artifact or 'none'}",
            "",
            "## Changed Files",
        ]
        if changed_files:
            for fname in changed_files:
                lines.append(f"- `{fname}`")
        else:
            lines.append("_No files changed_")

        lines.extend([
            "",
            "## Test Result",
            f"- **Command**: `{self.config.test_command}`",
            f"- **Exit Code**: {self._result.exit_code}",
            f"- **Test Passed**: {self._result.test_passed}",
            f"- **Duration**: {self._result.duration_ms}ms",
            "",
            "## Review Summary",
            f"- Reviewer Enabled: {self.config.enable_reviewer}",
            f"- Reviewer Approved: {self._result.reviewer_approved}",
            f"- Reviewer Rounds: {self._result.reviewer_rounds}",
            f"- Risk Level: {self._result.reviewer_risk_level}",
            "",
            "## Git Diff Summary",
        ])
        if diff.strip():
            changed = diff.count("\n+") - diff.count("\n+++")
            removed = diff.count("\n-") - diff.count("\n---")
            lines.append(f"- Lines added: {max(0, changed)}")
            lines.append(f"- Lines removed: {max(0, removed)}")
        else:
            lines.append("_No changes_")

        lines.extend([
            "",
            "## Trace Summary",
            f"- System Steps: {trace_stats.get('total_events', 0)}",
            f"- Edit Calls: {trace_stats.get('tool_calls', 0)}",
            f"- Test Runs: {trace_stats.get('test_runs', 0)}",
            f"- Retries: {self._retry_count}",
            "",
            "## Memory Update",
            f"Memory {'updated' if self._result.test_passed else 'not updated'} in `.codepilot/memory.json`",
            "",
            "## Final Status",
            self._result.status.value,
            "",
        ])

        final_report = self.run_dir / "final_report.md"
        final_report.write_text("\n".join(lines), encoding="utf-8")
        self._result.final_report_file = final_report

    def _count_trace_tool(self, tool_name: str) -> int:
        """Count occurrences of a tool in the trace file."""
        trace_file = self.run_dir / "trace.jsonl"
        if not trace_file.exists():
            return 0
        try:
            count = 0
            for line in trace_file.read_text(encoding="utf-8").strip().split("\n"):
                if tool_name in line:
                    try:
                        import json
                        e = json.loads(line)
                        if e.get("tool_name") == tool_name or e.get("operation") == tool_name:
                            count += 1
                    except Exception:
                        pass
            return count
        except Exception:
            return 0

    def _collect_changed_files(self) -> list[str]:
        try:
            result = subprocess.run(
                ["git", "diff", "--name-only"], cwd=str(self.config.repo_path),
                capture_output=True, text=True,
            )
            return [f.strip() for f in result.stdout.split("\n") if f.strip()]
        except Exception:
            return []

    def _update_memory(self, ctx: dict[str, Any]) -> None:
        current = self.memory_store.load() or {}
        past = current.get("past_tasks", [])
        past.append(self._result.task_id)
        current["past_tasks"] = past[-20:]
        fixes = current.get("past_fixes", [])
        if self._result.test_passed:
            fixes.append({
                "task_id": self._result.task_id,
                "task": self._result.task_prompt,
                "test": self.config.test_command,
                "duration_ms": self._result.duration_ms,
            })
            current["past_fixes"] = fixes[-20:]
        self.memory_store.save(current)
        self.trace_logger.log_milestone("memory_updated", ctx)
