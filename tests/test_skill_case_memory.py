"""Tests for Skill Case Memory v0.2.1."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.skills.case_memory import CaseMemory


class TestCaseMemory:
    @pytest.fixture
    def case_memory(self):
        skills_dir = Path(tempfile.mkdtemp())
        (skills_dir / "python_pytest_debug").mkdir(parents=True, exist_ok=True)
        return CaseMemory(skills_dir=skills_dir)

    def test_save_case_writes_file(self, case_memory):
        case_id = case_memory.save_case(
            skill_name="python_pytest_debug",
            task="Fix timeout",
            repo_name="buggy_config",
            failure_summary="Test failure: timeout is None",
            changed_files=["config_loader.py"],
            patch_summary="Added default value 30",
            test_command="pytest",
            success=True,
        )
        assert case_id.startswith("case_")

        cases_file = case_memory.skills_dir / "python_pytest_debug" / "cases.jsonl"
        assert cases_file.exists()

        cases = case_memory.load_cases("python_pytest_debug")
        assert len(cases) == 1
        assert cases[0]["success"] is True

    def test_load_cases_empty_for_missing_skill(self, case_memory):
        cases = case_memory.load_cases("nonexistent")
        assert cases == []

    def test_get_stats(self, case_memory):
        case_memory.save_case("python_pytest_debug", "Task 1", "repo1", "", [], "", "pytest", True)
        case_memory.save_case("python_pytest_debug", "Task 2", "repo2", "", [], "", "pytest", False)

        stats = case_memory.get_stats("python_pytest_debug")
        assert stats["case_count"] == 2
        assert stats["success_count"] == 1
        assert stats["success_rate"] == 0.5

    def test_compute_similarity(self, case_memory):
        case_memory.save_case("python_pytest_debug",
            "Fix timeout default value in config_loader.py",
            "buggy_config",
            "pytest failed: timeout returned None instead of 30",
            ["config_loader.py"],
            "Added default value",
            "pytest", True,
        )

        results = case_memory.compute_similarity(
            "python_pytest_debug",
            task_prompt="Fix timeout bug in config",
            failure_summary="timeout returned None",
            changed_files=["config_loader.py"],
        )
        assert len(results) == 1
        assert results[0]["similarity"] > 0

    def test_compute_similarity_empty(self, case_memory):
        results = case_memory.compute_similarity("python_pytest_debug", "Fix bug")
        assert results == []

    def test_multiple_cases_sorted_by_similarity(self, case_memory):
        case_memory.save_case("python_pytest_debug", "Fix timeout default", "repo1", "", [], "", "pytest", True)
        case_memory.save_case("python_pytest_debug", "Fix pagination offset bug", "repo2", "", [], "", "pytest", True)

        results = case_memory.compute_similarity(
            "python_pytest_debug",
            task_prompt="Fix timeout default value issue",
        )
        assert len(results) == 2
        # First result should be more similar to timeout query
        assert "timeout" in results[0]["task"].lower()
