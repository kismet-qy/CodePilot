"""
PlannerAgent v0.2.1 — LLM-powered planning with structured output.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import BaseAgent


class PlannerAgent(BaseAgent):
    """LLM-powered planner. Generates structured plan with risk/skill/review decisions."""

    name = "PlannerAgent"
    role = "planner"
    system_prompt = (
        "You are a senior software architect. Analyze the task and repository. "
        "Output a JSON plan with: plan_summary, target_files, risk_level, "
        "need_skill (bool), need_review (bool), and steps (list of strings). "
        "Do NOT suggest code edits. Only plan."
    )
    allowed_tools = ["repo_scan", "memory_search", "skill_match", "read_file", "grep", "glob"]
    forbidden_tools = ["edit_file", "write_file", "bash"]

    OUTPUT_SCHEMA = {
        "plan_summary": "...",
        "target_files": ["file1.py"],
        "risk_level": "low|medium|high",
        "need_skill": False,
        "need_review": False,
        "steps": ["step 1", "step 2"],
    }

    def run(self, context: dict[str, Any]) -> str:
        task = context.get("task_prompt", "")
        test = context.get("test_command", "")
        repo = str(context.get("repo_path", self.repo_path))
        memory = context.get("repo_memory", "")

        prompt = (
            f"Task: {task}\n"
            f"Test Command: {test}\n"
            f"Repository: {repo}\n"
            f"Memory: {memory}\n\n"
            f"Create a structured plan. Output as JSON with these fields:\n"
            f"{json.dumps(self.OUTPUT_SCHEMA, indent=2)}"
        )

        result = self.run_llm(prompt, "json")
        self._actions.append({"type": "plan_generated", "output": result})

        if self.trace:
            self.trace.log_milestone("subagent_plan_generated", {
                "agent": self.name,
                "risk_level": result.get("risk_level", "unknown"),
                "target_files": result.get("target_files", []),
                "need_skill": result.get("need_skill", False),
                "need_review": result.get("need_review", False),
            })

        # Write structured output
        run_dir = context.get("run_dir")
        if run_dir:
            out_dir = Path(run_dir) / "subagents"
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "planner_output.json").write_text(
                json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

        # Return markdown plan for backward compatibility
        plan_lines = [
            f"## Plan\n### Task: {task}",
            f"### Summary: {result.get('plan_summary', 'Plan generated')}",
            f"### Risk Level: {result.get('risk_level', 'low')}",
            f"### Target Files: {', '.join(result.get('target_files', []))}",
            "### Steps:",
        ]
        for i, step in enumerate(result.get("steps", []), 1):
            plan_lines.append(f"{i}. {step}")
        return "\n".join(plan_lines)

    def _mock_response(self, user_prompt: str) -> dict[str, Any]:
        return {
            "plan_summary": "Analyze the repository, identify the bug, apply a targeted fix, and verify with tests.",
            "target_files": ["target.py"],
            "risk_level": "low",
            "need_skill": False,
            "need_review": False,
            "steps": [
                "Explore repository structure",
                "Read relevant source files",
                "Identify the root cause",
                "Apply minimal fix",
                "Run tests to verify",
                "Review and finalize",
            ],
        }
