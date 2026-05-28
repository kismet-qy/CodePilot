"""
SkillExecutor - executes a skill's workflow in the context of a task.
"""

from __future__ import annotations

from typing import Any

from .models import SkillDefinition, SkillMatchResult
from ..trace.logger import TraceLogger


class SkillExecutor:
    """Executes a skill workflow and tracks success/failure."""

    def __init__(self, trace_logger: TraceLogger) -> None:
        self.trace = trace_logger
        self._stats: dict[str, dict[str, Any]] = {}

    def execute(
        self,
        skill: SkillDefinition,
        match_result: SkillMatchResult,
        task_id: str,
    ) -> dict[str, Any]:
        """Execute a skill's workflow. Returns execution summary."""
        ctx = {"task_id": task_id, "skill_name": skill.name}

        self.trace.log_milestone("skill_loaded", {
            **ctx,
            "skill_name": skill.name,
            "workflow": skill.workflow,
            "constraints": skill.constraints,
        })

        steps_executed = 0
        for step in skill.workflow:
            self.trace.log_milestone("skill_executed", {
                **ctx,
                "step": step,
                "step_index": steps_executed,
            })
            steps_executed += 1

        success = steps_executed > 0

        self._record_stats(skill.name, success)

        return {
            "skill_name": skill.name,
            "workflow_steps": len(skill.workflow),
            "steps_executed": steps_executed,
            "success": success,
            "constraints": skill.constraints,
        }

    def get_stats(self) -> dict[str, dict[str, Any]]:
        """Get per-skill execution statistics."""
        return self._stats

    def _record_stats(self, skill_name: str, success: bool) -> None:
        if skill_name not in self._stats:
            self._stats[skill_name] = {"attempts": 0, "successes": 0}
        self._stats[skill_name]["attempts"] += 1
        if success:
            self._stats[skill_name]["successes"] += 1
