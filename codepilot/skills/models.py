"""
Skill data models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SkillMatchResult:
    """Result from matching a task against available skills."""
    skill_name: str
    score: int
    confidence: float
    matched_triggers: list[str] = field(default_factory=list)
    selected_workflow: list[str] = field(default_factory=list)


@dataclass
class SkillDefinition:
    """A skill definition loaded from .skills directory."""
    name: str
    description: str
    triggers: list[str] = field(default_factory=list)
    tech_stack: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    workflow: list[str] = field(default_factory=list)
    constraints: dict[str, Any] = field(default_factory=dict)
    examples: list[dict[str, Any]] = field(default_factory=list)
    history_success_rate: float = 0.0
    history_usage_count: int = 0
