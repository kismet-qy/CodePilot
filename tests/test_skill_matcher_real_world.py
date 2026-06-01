"""Test SkillMatcher for real-world repo scenarios."""

import pytest
from codepilot.skills.registry import SkillRegistry


def test_slug_task_does_not_match_async_await_fix():
    """Slug/separator/normalize tasks must NOT match async_await_fix."""
    registry = SkillRegistry()
    task = (
        "Slug generation produces leading or trailing separator characters "
        "in the output when the input text contains leading/trailing whitespace "
        "or special characters. The slug should never start or end with a separator."
    )
    matches = registry.match(task)
    top = matches[0] if matches else None
    if top:
        assert top.skill_name != "async_await_fix", (
            f"slug/separator task should NOT match async_await_fix, got {top.skill_name}"
        )


def test_slug_task_matches_string_normalization_fix():
    """Slug task should have string_normalization_fix as a top candidate."""
    registry = SkillRegistry()
    task = (
        "Slug generation produces leading or trailing separator characters. "
        "The slug should never start or end with a separator character."
    )
    matches = registry.match(task)
    skill_names = [m.skill_name for m in matches[:3]]
    assert "string_normalization_fix" in skill_names, (
        f"slug task should match string_normalization_fix, got {skill_names}"
    )


def test_async_task_still_matches_async_await_fix():
    """Async/await/coroutine tasks should still match async_await_fix."""
    registry = SkillRegistry()
    task = (
        "Fix fetch_user_name in async_service.py: add missing await keyword "
        "to the coroutine call, ensure pytest passes."
    )
    matches = registry.match(task)
    skill_names = [m.skill_name for m in matches[:3]]
    assert "async_await_fix" in skill_names, (
        f"async task should match async_await_fix, got {skill_names}"
    )


def test_async_task_top_is_async_await_fix():
    """For a clear async task, async_await_fix should be the top match."""
    registry = SkillRegistry()
    task = (
        "Fix fetch_user_name: add missing await for the coroutine. "
        "The function calls _fetch_user_name_from_db but does not await it."
    )
    matches = registry.match(task)
    top = matches[0] if matches else None
    if top:
        assert top.skill_name == "async_await_fix", (
            f"clear async task should have async_await_fix as top, got {top.skill_name}"
        )
