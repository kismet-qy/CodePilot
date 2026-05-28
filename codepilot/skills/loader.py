"""
SkillLoader - loads skills from .skills/ directory.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .models import SkillDefinition


class SkillLoader:
    """Loads skill definitions from .skills/ directory."""

    def __init__(self, skills_dir: Path = None) -> None:
        if skills_dir is None:
            # Look for .skills/ relative to project root
            self.skills_dir = Path(".skills")
        else:
            self.skills_dir = Path(skills_dir)

    def load_all(self) -> list[SkillDefinition]:
        """Load all skills from the skills directory."""
        skills: list[SkillDefinition] = []
        if not self.skills_dir.exists():
            return skills

        for skill_dir in self.skills_dir.iterdir():
            if not skill_dir.is_dir():
                continue
            skill = self.load_one(skill_dir)
            if skill:
                skills.append(skill)
        return skills

    def load_one(self, skill_dir: Path) -> SkillDefinition | None:
        """Load a single skill from its directory."""
        skill_md = skill_dir / "SKILL.md"
        workflow_file = skill_dir / "workflow.yaml"
        examples_file = skill_dir / "examples.json"

        if not skill_md.exists():
            return None

        name = skill_dir.name
        description = ""
        triggers: list[str] = []
        tech_stack: list[str] = []
        tools: list[str] = []
        workflow: list[str] = []
        constraints: dict[str, Any] = {}
        examples: list[dict[str, Any]] = []

        # Parse SKILL.md
        md_content = skill_md.read_text(encoding="utf-8")
        description = md_content[:200]  # First 200 chars as description

        # Parse workflow.yaml
        if workflow_file.exists():
            try:
                wf_data = yaml.safe_load(workflow_file.read_text(encoding="utf-8"))
                if wf_data:
                    triggers = wf_data.get("triggers", [])
                    tech_stack = wf_data.get("tech_stack", [])
                    tools = wf_data.get("tools", [])
                    workflow = wf_data.get("workflow", [])
                    constraints = wf_data.get("constraints", {})
            except Exception:
                pass

        # Parse examples.json
        if examples_file.exists():
            try:
                examples = json.loads(examples_file.read_text(encoding="utf-8"))
            except Exception:
                pass

        return SkillDefinition(
            name=name,
            description=description,
            triggers=triggers,
            tech_stack=tech_stack,
            tools=tools,
            workflow=workflow,
            constraints=constraints,
            examples=examples,
        )
