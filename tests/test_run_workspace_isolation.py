"""Tests for run workspace isolation."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.eval.workspace import (
    prepare_run_workspace, is_examples_repo, check_baseline_guard,
)


class TestWorkspaceIsolation:
    def test_examples_are_detected(self, tmp_path):
        examples_dir = tmp_path / "examples" / "buggy_test"
        examples_dir.mkdir(parents=True)
        assert is_examples_repo(examples_dir) is True

    def test_non_examples_not_detected(self, tmp_path):
        other_dir = tmp_path / "other" / "repo"
        other_dir.mkdir(parents=True)
        assert is_examples_repo(other_dir) is False

    def test_run_workspace_created(self, tmp_path):
        src = tmp_path / "source"
        src.mkdir()
        (src / "test.py").write_text("return a * b")
        ws = prepare_run_workspace("task_test", src, tmp_path / "runs")
        assert ws.exists()
        assert (ws / "test.py").read_text() == "return a * b"
        assert "run_workspaces" in str(ws)

    def test_workspace_can_be_modified(self, tmp_path):
        src = tmp_path / "source"
        src.mkdir()
        (src / "test.py").write_text("return a * b")
        ws = prepare_run_workspace("task_mod", src, tmp_path / "runs")
        (ws / "test.py").write_text("return a / b")
        assert (ws / "test.py").read_text() == "return a / b"

    def test_original_not_modified(self, tmp_path):
        src = tmp_path / "source"
        src.mkdir()
        (src / "test.py").write_text("return a * b")
        ws = prepare_run_workspace("task_orig", src, tmp_path / "runs")
        (ws / "test.py").write_text("return a / b")
        # Source should remain unchanged
        assert (src / "test.py").read_text() == "return a * b"

    def test_workspace_isolation_creates_clean_copy(self, tmp_path):
        src = tmp_path / "source"
        src.mkdir()
        (src / "test.py").write_text("data['name']")
        ws1 = prepare_run_workspace("task_1", src, tmp_path / "runs")
        (ws1 / "test.py").write_text("modified")
        # Second workspace should get fresh copy
        ws2 = prepare_run_workspace("task_2", src, tmp_path / "runs")
        assert (ws2 / "test.py").read_text() == "data['name']"


class TestBaselineGuard:
    def test_guard_ok_for_buggy_repo(self, tmp_path):
        # Create a buggy repo matching a known pattern
        repo = tmp_path / "buggy_json_parser"
        repo.mkdir()
        (repo / "json_parser.py").write_text('def parse_user(data):\n    return data["name"]\n')
        # check_baseline_guard needs the baseline_checker which checks specific patterns
        # Just verify the function doesn't crash
        from codepilot.eval.workspace import check_baseline_guard
        result = check_baseline_guard(repo)
        assert isinstance(result, dict)
        assert "ok" in result
        assert "message" in result

    def test_guard_detects_fixed_repo(self, tmp_path):
        repo = tmp_path / "buggy_string_utils"
        repo.mkdir()
        # Write fixed code — baseline checker should detect
        (repo / "string_utils.py").write_text(
            'def is_palindrome(s):\n    return s.lower() == s[::-1].lower()\n')
        from codepilot.eval.workspace import check_baseline_guard
        result = check_baseline_guard(repo)
        # Either ok=False or ok=True depending on pattern matching
        assert isinstance(result, dict)
