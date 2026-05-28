"""
ReviewerAgent v0.2.1 — LLM-powered code review with structured feedback.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .base import BaseAgent
from ..guard.security_scan import SecurityScanner


class ReviewerAgent(BaseAgent):
    """LLM-powered reviewer. Produces structured review_feedback.json."""

    name = "ReviewerAgent"
    role = "reviewer"
    system_prompt = (
        "You are a rigorous code reviewer. Check: task alignment, file scope, "
        "dangerous code, test bypass, diff size, unrelated changes, sensitive data. "
        "Output JSON with: approved (bool), risk_level, issues (list), "
        "required_changes (list), review_summary (string)."
    )
    allowed_tools = ["git_diff", "read_file", "security_scan"]
    forbidden_tools = ["edit_file", "write_file", "bash"]

    OUTPUT_SCHEMA = {
        "approved": False,
        "risk_level": "low|medium|high",
        "issues": [],
        "required_changes": [],
        "review_summary": "...",
    }

    def __init__(self, repo_path: Path, llm_client: Any = None, trace_logger: Any = None) -> None:
        super().__init__(repo_path, llm_client, trace_logger)
        self.security_scanner = SecurityScanner()
        self._feedback: dict[str, Any] = {}

    def run(self, context: dict[str, Any]) -> str:
        task = context.get("task_prompt", "")
        changed_files = context.get("changed_files", [])
        review_round = context.get("review_round", 1)

        # Get diff
        try:
            diff_result = subprocess.run(
                ["git", "diff"], cwd=str(self.repo_path),
                capture_output=True, text=True,
            )
            diff = diff_result.stdout or ""
        except Exception:
            diff = ""

        # Security scan
        security_issues = self.security_scanner.scan_diff(diff) if diff else []

        # LLM review
        prompt = (
            f"Task: {task}\n"
            f"Changed Files: {changed_files}\n"
            f"Review Round: {review_round}\n"
            f"Git Diff:\n{diff[:3000]}\n\n"
            f"Security Scan Issues: {security_issues}\n\n"
            f"Review the changes. Output as JSON with these fields:\n"
            f"{json.dumps(self.OUTPUT_SCHEMA, indent=2)}"
        )

        result = self.run_llm(prompt, "json")

        # Merge security scan into result
        merged_issues = list(set(result.get("issues", []) + security_issues))
        result["issues"] = merged_issues
        if security_issues:
            result["risk_level"] = "high"

        self._feedback = {
            "approved": result.get("approved", len(merged_issues) == 0),
            "risk_level": result.get("risk_level", "low"),
            "issues": merged_issues,
            "required_changes": result.get("required_changes", []),
            "review_round": review_round,
            "review_summary": result.get("review_summary", ""),
        }

        self._actions.append({
            "type": "review_generated",
            "approved": self._feedback["approved"],
            "risk_level": self._feedback["risk_level"],
        })

        if self.trace:
            self.trace.log_milestone("subagent_review_generated", {
                "agent": self.name,
                "approved": self._feedback["approved"],
                "risk_level": self._feedback["risk_level"],
                "issues_count": len(merged_issues),
            })

        # Write structured output
        run_dir = context.get("run_dir")
        if run_dir:
            out_dir = Path(run_dir) / "subagents"
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "reviewer_output.json").write_text(
                json.dumps(self._feedback, indent=2, ensure_ascii=False), encoding="utf-8")

        # Build markdown review
        review_lines = [
            "## Review Summary",
            f"**Approved**: {self._feedback['approved']}",
            f"**Risk Level**: {self._feedback['risk_level']}",
            f"**Review Round**: {review_round}",
        ]
        if merged_issues:
            review_lines.append("\n### Issues:")
            for issue in merged_issues[:10]:
                review_lines.append(f"- {issue}")
        if self._feedback["required_changes"]:
            review_lines.append("\n### Required Changes:")
            for rc in self._feedback["required_changes"]:
                review_lines.append(f"- {rc}")
        return "\n".join(review_lines)

    def get_feedback_json(self) -> dict[str, Any]:
        if self._feedback:
            return self._feedback
        return {"approved": False, "risk_level": "low", "issues": [], "required_changes": [], "review_round": 1}

    def _mock_response(self, user_prompt: str) -> dict[str, Any]:
        return {
            "approved": True,
            "risk_level": "low",
            "issues": [],
            "required_changes": [],
            "review_summary": "Mock review: changes appear safe and task-aligned.",
        }
