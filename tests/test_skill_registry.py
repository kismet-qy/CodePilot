"""Tests for Skill Registry."""
import pytest
from pathlib import Path
import tempfile

from codepilot.skills.loader import SkillLoader
from codepilot.skills.matcher import SkillMatcher
from codepilot.skills.registry import SkillRegistry
from codepilot.skills.models import SkillDefinition
from codepilot.skills.skill_stats import SkillStats
from codepilot.skills.executor import SkillExecutor
from codepilot.trace.logger import TraceLogger


class TestSkillLoader:
    def test_load_all_skills(self):
        loader = SkillLoader()
        skills = loader.load_all()
        assert len(skills) >= 6  # all 6 built-in skills
        skill_names = {s.name for s in skills}
        assert "python_pytest_debug" in skill_names
        assert "json_parser_fix" in skill_names
        assert "async_await_fix" in skill_names
        assert "config_default_fix" in skill_names
        assert "pagination_bug_fix" in skill_names
        assert "order_total_discount_fix" in skill_names

    def test_skill_has_workflow(self):
        loader = SkillLoader()
        skills = loader.load_all()
        for s in skills:
            assert s.name
            assert isinstance(s.workflow, list)

    def test_skill_has_triggers(self):
        loader = SkillLoader()
        skills = loader.load_all()
        for s in skills:
            assert isinstance(s.triggers, list)
            assert isinstance(s.tech_stack, list)


class TestSkillMatcher:
    def test_match_pytest_task(self):
        skills = SkillLoader().load_all()
        matcher = SkillMatcher(skills)
        results = matcher.match("Fix pytest failure in test_calculator")
        assert len(results) > 0
        top_name = results[0].skill_name
        assert top_name in ("python_pytest_debug", "async_await_fix", "pagination_bug_fix", "algorithm_boundary_fix")

    def test_match_json_task(self):
        skills = SkillLoader().load_all()
        matcher = SkillMatcher(skills)
        results = matcher.match("Fix KeyError in JSON parser")
        top = results[0]
        assert top.skill_name in ("json_parser_fix", "python_pytest_debug")

    def test_match_pagination_task(self):
        skills = SkillLoader().load_all()
        matcher = SkillMatcher(skills)
        results = matcher.match("Fix pagination offset calculation")
        assert any("pagination" in r.skill_name for r in results[:3])

    def test_match_score_fields(self):
        skills = SkillLoader().load_all()
        matcher = SkillMatcher(skills)
        results = matcher.match("Fix bug")
        for r in results:
            assert r.score >= 0
            assert 0 <= r.confidence <= 1
            assert isinstance(r.matched_triggers, list)

    def test_pick_top(self):
        skills = SkillLoader().load_all()
        matcher = SkillMatcher(skills)
        results = matcher.match("Fix config default timeout")
        top = matcher.pick_top(results)
        assert top is not None
        assert "config" in top.skill_name


class TestSkillRegistry:
    def test_list_skills(self):
        reg = SkillRegistry()
        skills = reg.list_skills()
        assert len(skills) >= 7  # 6 original + string_normalization_fix

    def test_get_skill(self):
        reg = SkillRegistry()
        skill = reg.get_skill("python_pytest_debug")
        assert skill is not None
        assert skill.name == "python_pytest_debug"
        assert any("pytest" in t for t in skill.triggers)

    def test_get_skill_not_found(self):
        reg = SkillRegistry()
        assert reg.get_skill("nonexistent") is None

    def test_match(self):
        reg = SkillRegistry()
        results = reg.match("Fix pytest test failure")
        assert len(results) > 0

    def test_get_stats(self):
        reg = SkillRegistry()
        stats = reg.get_stats()
        assert stats["total_skills"] >= 7


class TestSkillStats:
    def test_record_and_get(self):
        stats = SkillStats(stats_file=Path(tempfile.mkdtemp()) / "stats.json")
        stats.record_usage("python_pytest_debug", True, 100)
        stats.record_usage("python_pytest_debug", False, 200)
        rate = stats.get_success_rate("python_pytest_debug")
        assert rate == 0.5

    def test_get_all_stats(self):
        stats = SkillStats(stats_file=Path(tempfile.mkdtemp()) / "stats.json")
        stats.record_usage("test_skill", True, 50)
        all_stats = stats.get_all_stats()
        assert "test_skill" in all_stats
        assert all_stats["test_skill"]["success_rate"] == 1.0


class TestSkillExecutor:
    def test_execute(self):
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
            trace = TraceLogger(Path(f.name))
        executor = SkillExecutor(trace)

        skill = SkillDefinition(
            name="test_skill",
            description="Test",
            triggers=["test"],
            workflow=["step1", "step2"],
        )
        from codepilot.skills.models import SkillMatchResult
        match = SkillMatchResult(
            skill_name="test_skill",
            score=10,
            confidence=0.9,
            selected_workflow=["step1", "step2"],
        )
        result = executor.execute(skill, match, "task_1")
        assert result["success"] is True
        assert result["steps_executed"] == 2
