"""Test SkillMatcher for algorithm boundary tasks."""

import pytest
from codepilot.skills.registry import SkillRegistry


def test_hamming_task_matches_algorithm_boundary():
    registry = SkillRegistry()
    task = "Hamming distance returns 0 for unequal-length strings, ignoring extra characters in the longer string."
    matches = registry.match(task)
    names = [m.skill_name for m in matches[:3]]
    assert "algorithm_boundary_fix" in names, f"expected algorithm_boundary_fix, got {names}"


def test_hamming_task_not_string_normalization():
    registry = SkillRegistry()
    task = "Hamming distance returns 0 for unequal-length strings."
    matches = registry.match(task)
    top = matches[0] if matches else None
    if top:
        assert top.skill_name != "string_normalization_fix", (
            f"hamming task should NOT match string_normalization_fix, got {top.skill_name}"
        )


def test_slug_still_matches_string_normalization():
    registry = SkillRegistry()
    task = "Slug generation produces leading separator characters."
    matches = registry.match(task)
    names = [m.skill_name for m in matches[:3]]
    assert "string_normalization_fix" in names


def test_async_still_matches_async():
    registry = SkillRegistry()
    task = "Fix missing await in async function fetch_user_name."
    matches = registry.match(task)
    names = [m.skill_name for m in matches[:3]]
    assert "async_await_fix" in names


def test_levenshtein_boundary_matches_algorithm():
    registry = SkillRegistry()
    task = "Levenshtein distance returns wrong value for empty string input."
    matches = registry.match(task)
    names = [m.skill_name for m in matches[:3]]
    assert "algorithm_boundary_fix" in names
