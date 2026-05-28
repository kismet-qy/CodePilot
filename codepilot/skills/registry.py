"""
SkillRegistry - central registry for all skills.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from .models import SkillDefinition, SkillMatchResult
from .loader import SkillLoader
from .matcher import SkillMatcher


class SkillRegistry:
    """Central registry for loading, matching, and managing skills."""

    def __init__(self, skills_dir: Path = None) -> None:
        self.loader = SkillLoader(skills_dir)
        self._skills: dict[str, SkillDefinition] = {}
        self._matcher: Optional[SkillMatcher] = None
        self.load()

    def load(self) -> None:
        """Load all skills from .skills/."""
        all_skills = self.loader.load_all()
        self._skills = {s.name: s for s in all_skills}
        self._matcher = SkillMatcher(list(self._skills.values()))

    def list_skills(self) -> list[dict[str, Any]]:
        """List all registered skills."""
        return [
            {
                "name": s.name,
                "description": s.description[:100],
                "triggers": s.triggers,
                "tech_stack": s.tech_stack,
                "tools": s.tools,
                "workflow": s.workflow,
            }
            for s in self._skills.values()
        ]

    def get_skill(self, name: str) -> Optional[SkillDefinition]:
        """Get a skill by name."""
        return self._skills.get(name)

    def match(self, task_prompt: str, tech_stack: list[str] = None, test_stderr: str = "") -> list[SkillMatchResult]:
        """Match task against all skills."""
        if not self._matcher:
            return []
        return self._matcher.match(task_prompt, tech_stack, test_stderr)

    def get_stats(self) -> dict[str, Any]:
        """Get aggregate skill statistics."""
        return {
            "total_skills": len(self._skills),
            "skill_names": list(self._skills.keys()),
            "avg_triggers": (
                sum(len(s.triggers) for s in self._skills.values()) / max(len(self._skills), 1)
            ),
        }
