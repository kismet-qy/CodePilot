"""
SkillMatcher - matches tasks against available skills using scoring.
"""

from __future__ import annotations

from typing import Any

from .models import SkillDefinition, SkillMatchResult


class SkillMatcher:
    """Matches a task against registered skills and picks the best one."""

    TRIGGER_WEIGHT = 3
    TECH_STACK_WEIGHT = 2
    KEYWORD_WEIGHT = 2
    FAILURE_TYPE_WEIGHT = 2
    HISTORY_WEIGHT = 1

    def __init__(self, skills: list[SkillDefinition]) -> None:
        self.skills = skills

    def match(
        self,
        task_prompt: str,
        tech_stack: list[str] = None,
        test_stderr: str = "",
    ) -> list[SkillMatchResult]:
        """Score all skills against a task. Returns sorted list."""
        tech_stack = tech_stack or []
        results: list[SkillMatchResult] = []

        # Anti-match keywords: skills that should NOT match certain contexts
        _ANTI_MATCH: dict[str, list[str]] = {
            "async_await_fix": [
                "slug", "slugify", "separator", "whitespace", "strip",
                "normalize", "leading", "trailing", "dash", "hyphen",
                "lowercase", "string", "text", "punctuation",
            ],
            "string_normalization_fix": [
                "hamming", "levenshtein", "edit distance",
                "distance metric", "algorithm", "unequal length",
                "different length", "normalized distance",
            ],
        }

        for skill in self.skills:
            score = 0
            matched_triggers: list[str] = []

            # Anti-match check: if task context contradicts this skill, skip it
            anti_kw = _ANTI_MATCH.get(skill.name, [])
            if anti_kw and any(k in task_prompt.lower() for k in anti_kw):
                results.append(SkillMatchResult(
                    skill_name=skill.name,
                    score=0,
                    confidence=0.0,
                    matched_triggers=[],
                    selected_workflow=skill.workflow,
                ))
                continue

            # Trigger match
            for trigger in skill.triggers:
                if trigger.lower() in task_prompt.lower():
                    score += self.TRIGGER_WEIGHT
                    matched_triggers.append(trigger)

            # Tech stack match
            for tech in skill.tech_stack:
                if tech.lower() in " ".join(tech_stack).lower():
                    score += self.TECH_STACK_WEIGHT

            # Keyword match from task prompt
            skill_keywords = skill.name.replace("_", " ").split()
            for kw in skill_keywords:
                if kw.lower() in task_prompt.lower():
                    score += self.KEYWORD_WEIGHT

            # Failure type match (from test stderr)
            if test_stderr:
                failure_keywords = {
                    "pytest": ["assertion error", "test failed", "pytest"],
                    "json": ["json", "keyerror", "parse error"],
                    "async": ["await", "coroutine", "async"],
                    "config": ["timeout", "config", "default"],
                    "pagination": ["pagination", "offset", "page"],
                    "order": ["order", "total", "discount"],
                }
                for cat, keywords in failure_keywords.items():
                    if cat in skill.name:
                        for kw in keywords:
                            if kw.lower() in test_stderr.lower():
                                score += self.FAILURE_TYPE_WEIGHT
                                break

            # History success rate bonus
            if skill.history_success_rate > 0.8:
                score += self.HISTORY_WEIGHT

            max_possible = (
                len(skill.triggers) * self.TRIGGER_WEIGHT +
                len(skill.tech_stack) * self.TECH_STACK_WEIGHT +
                self.KEYWORD_WEIGHT * 2 +
                self.FAILURE_TYPE_WEIGHT +
                self.HISTORY_WEIGHT
            )
            confidence = min(1.0, score / max(max_possible, 1))

            results.append(SkillMatchResult(
                skill_name=skill.name,
                score=score,
                confidence=round(confidence, 2),
                matched_triggers=matched_triggers,
                selected_workflow=skill.workflow,
            ))

        return sorted(results, key=lambda r: r.score, reverse=True)

    def pick_top(self, results: list[SkillMatchResult]) -> SkillMatchResult | None:
        """Pick the top-scoring skill match."""
        return results[0] if results else None
