"""
ReActStateManager - manages the ReAct state throughout the execution loop.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from .schemas import ReActState, ReActStep, Observation, Reflection


class ReActStateManager:
    """Manages and persists the state of a ReAct execution."""

    def __init__(self, task_id: str, repo_path: Path, task_prompt: str, test_command: str, mode: str = "react"):
        self.state = ReActState(
            task_id=task_id,
            repo_path=str(repo_path),
            task_prompt=task_prompt,
            test_command=test_command,
            mode=mode,
        )

    def add_step(self, step: ReActStep) -> None:
        self.state.steps.append(step)

    def add_observation(self, obs: Observation) -> None:
        self.state.observations.append(obs)

    def add_reflection(self, reflection: Reflection) -> None:
        self.state.reflections.append(reflection)

    def set_plan(self, plan: str) -> None:
        self.state.plan = plan

    def add_changed_file(self, file_path: str) -> None:
        if file_path not in self.state.changed_files:
            self.state.changed_files.append(file_path)

    def add_test_result(self, result: dict[str, Any]) -> None:
        self.state.test_results.append(result)

    def increment_round(self) -> int:
        self.state.current_round += 1
        return self.state.current_round

    def is_max_rounds(self) -> bool:
        return self.state.current_round >= self.state.max_rounds

    def finalize(self, status: str) -> None:
        self.state.final_status = status

    def get_summary(self) -> dict[str, Any]:
        return {
            "task_id": self.state.task_id,
            "current_round": self.state.current_round,
            "max_rounds": self.state.max_rounds,
            "steps_count": len(self.state.steps),
            "observations_count": len(self.state.observations),
            "reflections_count": len(self.state.reflections),
            "changed_files": self.state.changed_files,
            "final_status": self.state.final_status,
        }
