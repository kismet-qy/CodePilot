"""
ReAct schemas - data structures for the ReAct loop.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class ReActStep:
    """A single step in the ReAct loop."""
    step_index: int
    phase: str
    reasoning_summary: str
    action_type: str = ""
    tool_name: str = ""
    tool_args: dict[str, Any] = field(default_factory=dict)
    observation_summary: str = ""
    success: bool = False
    error: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class ActionRequest:
    """An action the agent wants to perform."""
    tool_name: str
    args: dict[str, Any] = field(default_factory=dict)
    risk_level: str = "low"
    requires_permission: bool = False


@dataclass
class Observation:
    """Observation from a tool execution."""
    tool_name: str
    output_summary: str
    artifact_id: str = ""
    success: bool = True
    error: str = ""


@dataclass
class Reflection:
    """Reflection on previous action results."""
    previous_action: str = ""
    what_worked: str = ""
    what_failed: str = ""
    next_strategy: str = ""


@dataclass
class ReActState:
    """Full state of a ReAct task execution."""
    task_id: str = ""
    repo_path: str = ""
    task_prompt: str = ""
    test_command: str = ""
    mode: str = "react"
    current_round: int = 0
    max_rounds: int = 6
    plan: str = ""
    steps: list[ReActStep] = field(default_factory=list)
    observations: list[Observation] = field(default_factory=list)
    reflections: list[Reflection] = field(default_factory=list)
    changed_files: list[str] = field(default_factory=list)
    test_results: list[dict[str, Any]] = field(default_factory=list)
    final_status: str = "pending"

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "repo_path": self.repo_path,
            "task_prompt": self.task_prompt,
            "test_command": self.test_command,
            "mode": self.mode,
            "current_round": self.current_round,
            "max_rounds": self.max_rounds,
            "plan": self.plan,
            "steps": [
                {
                    "step_index": s.step_index,
                    "phase": s.phase,
                    "reasoning_summary": s.reasoning_summary,
                    "action_type": s.action_type,
                    "tool_name": s.tool_name,
                    "tool_args": s.tool_args,
                    "observation_summary": s.observation_summary,
                    "success": s.success,
                    "error": s.error,
                    "created_at": s.created_at,
                }
                for s in self.steps
            ],
            "observations": [
                {
                    "tool_name": o.tool_name,
                    "output_summary": o.output_summary,
                    "artifact_id": o.artifact_id,
                    "success": o.success,
                    "error": o.error,
                }
                for o in self.observations
            ],
            "reflections": [
                {
                    "previous_action": r.previous_action,
                    "what_worked": r.what_worked,
                    "what_failed": r.what_failed,
                    "next_strategy": r.next_strategy,
                }
                for r in self.reflections
            ],
            "changed_files": self.changed_files,
            "test_results": self.test_results,
            "final_status": self.final_status,
        }

    def to_jsonl(self) -> str:
        step_lines = []
        for s in self.steps:
            step_lines.append(json.dumps({
                "step_index": s.step_index,
                "phase": s.phase,
                "reasoning_summary": s.reasoning_summary,
                "action_type": s.action_type,
                "tool_name": s.tool_name,
                "observation_summary": s.observation_summary,
                "success": s.success,
                "error": s.error,
                "created_at": s.created_at,
            }, ensure_ascii=False))
        return "\n".join(step_lines) + "\n" if step_lines else ""
