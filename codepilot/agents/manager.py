"""
AgentManager v0.2.1 — orchestrates multi-agent workflow with LLM-powered agents.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .planner import PlannerAgent
from .explorer import ExplorerAgent
from .coder import CoderAgent
from .tester import TesterAgent
from .reviewer import ReviewerAgent
from ..trace.logger import TraceLogger
from ..guard.security_scan import SecurityScanner


class AgentManager:
    """Orchestrates multi-agent task execution. Supports LLM-powered agents."""

    def __init__(
        self,
        repo_path: Path,
        trace_logger: TraceLogger,
        llm_client: Any = None,
        max_reviewer_rounds: int = 2,
    ) -> None:
        self.repo_path = repo_path
        self.trace = trace_logger
        self.llm_client = llm_client
        self.max_reviewer_rounds = max_reviewer_rounds
        self.security_scanner = SecurityScanner()

        # Create agents with LLM client where appropriate
        self.planner = PlannerAgent(repo_path, llm_client, trace_logger)
        self.explorer = ExplorerAgent(repo_path, llm_client, trace_logger)
        self.coder = CoderAgent(repo_path, llm_client, trace_logger)
        self.tester = TesterAgent(repo_path, llm_client, trace_logger)
        self.reviewer = ReviewerAgent(repo_path, llm_client, trace_logger)

    def run(self, context: dict[str, Any]) -> dict[str, Any]:
        """Execute the full multi-agent pipeline."""
        task_id = context.get("task_id", "unknown")
        run_dir = context.get("run_dir")
        ctx = {"task_id": task_id}
        if run_dir:
            context["run_dir"] = run_dir

        results: dict[str, Any] = {
            "agents_used": [],
            "planner_steps": 0,
            "explored_files": [],
            "coder_edits": 0,
            "test_runs": 0,
            "reviewer_approved": False,
            "reviewer_rounds": 0,
            "review_reject_reasons": [],
            "subagent_llm_requests": 0,
            "planner_llm_used": False,
            "coder_llm_used": False,
            "reviewer_llm_used": False,
        }

        # 1. Planner
        self.trace.log_milestone("subagent_started", {**ctx, "agent": "PlannerAgent"})
        plan = self.planner.run(context)
        results["agents_used"].append("PlannerAgent")
        results["planner_steps"] = len(self.planner._actions)
        results["planner_llm_used"] = not self.planner._mock_llm
        context["plan"] = plan
        self.trace.log_milestone("subagent_finished", {**ctx, "agent": "PlannerAgent"})

        # 2. Explorer
        self.trace.log_milestone("subagent_started", {**ctx, "agent": "ExplorerAgent"})
        exploration = self.explorer.run(context)
        results["agents_used"].append("ExplorerAgent")
        results["explored_files"] = [
            str(f.relative_to(self.repo_path))
            for f in self.repo_path.glob("**/*.py")
        ]
        context["exploration"] = exploration
        self.trace.log_milestone("subagent_finished", {**ctx, "agent": "ExplorerAgent"})

        # 3. Coder
        self.trace.log_milestone("subagent_started", {**ctx, "agent": "CoderAgent"})
        coder_summary = self.coder.run(context)
        results["agents_used"].append("CoderAgent")
        results["coder_edits"] = len(self.coder._actions)
        results["coder_llm_used"] = not self.coder._mock_llm
        self.trace.log_milestone("subagent_finished", {**ctx, "agent": "CoderAgent"})

        # 4. Tester
        self.trace.log_milestone("subagent_started", {**ctx, "agent": "TesterAgent"})
        test_summary = self.tester.run(context)
        results["agents_used"].append("TesterAgent")
        results["test_runs"] = 1
        context["test_summary"] = test_summary
        self.trace.log_milestone("subagent_finished", {**ctx, "agent": "TesterAgent"})

        # 5. Reviewer loop
        for round_num in range(1, self.max_reviewer_rounds + 1):
            self.trace.log_milestone("reviewer_started", {**ctx, "round": round_num})
            context["review_round"] = round_num
            review_summary = self.reviewer.run(context)
            feedback = self.reviewer.get_feedback_json()

            self.trace.log_milestone("reviewer_finished", {
                **ctx, "round": round_num,
                "approved": feedback["approved"],
                "risk_level": feedback["risk_level"],
            })

            results["reviewer_rounds"] = round_num
            results["reviewer_llm_used"] = not self.reviewer._mock_llm

            if feedback["approved"]:
                results["reviewer_approved"] = True
                results["agents_used"].append("ReviewerAgent")
                break
            else:
                results["review_reject_reasons"].extend(feedback.get("issues", []))
                if round_num < self.max_reviewer_rounds:
                    context["review_feedback"] = feedback
                    self.trace.log_milestone("subagent_started", {**ctx, "agent": "CoderAgent (retry)"})
                    self.coder.run(context)
                    self.trace.log_milestone("subagent_finished", {**ctx, "agent": "CoderAgent (retry)"})

        return results
