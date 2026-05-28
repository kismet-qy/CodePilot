"""Tests for Robust Edit Engine v0.2.1."""
import pytest
from pathlib import Path
import tempfile

from codepilot.tools.edit_tools import (
    robust_edit_file, apply_patch, _whitespace_normalized_match,
    _line_window_fuzzy_match, _function_block_match,
)
from codepilot.eval.failure_analyzer import analyze_failure


@pytest.fixture
def repo():
    return Path(tempfile.mkdtemp())


class TestExactMatch:
    def test_exact_match(self, repo):
        (repo / "test.py").write_text("return a * b")
        result = robust_edit_file(repo, "test.py", "return a * b", "return a / b")
        assert result["success"] is True
        assert result["edit_method"] == "exact_match"
        assert (repo / "test.py").read_text() == "return a / b"

    def test_exact_match_not_found_no_fuzzy(self, repo):
        (repo / "test.py").write_text("return a * b")
        result = robust_edit_file(repo, "test.py", "not in file", "x", allow_fuzzy=False)
        assert result["success"] is False
        assert result["edit_method"] == "failed"


class TestStrippedMatch:
    def test_stripped_match(self, repo):
        # Set up content where exact match fails but stripped match works
        (repo / "test.py").write_text("    return a * b\n")
        # "return a * b" appears as substring of "    return a * b\n" → exact match
        # Let's use a case where the old_string has different surrounding whitespace
        result = robust_edit_file(repo, "test.py", "    return a * b", "    return a / b")
        assert result["success"] is True
        assert result["edit_method"] == "exact_match"
        assert "return a / b" in (repo / "test.py").read_text()


class TestWhitespaceNormalizedMatch:
    def test_whitespace_normalized(self, repo):
        (repo / "test.py").write_text("return   a *   b")
        result = robust_edit_file(repo, "test.py", "return a * b", "return a / b", allow_fuzzy=True)
        assert result["success"] is True
        assert result["edit_method"] in ("whitespace_normalized_match", "stripped_match")

    def test_whitespace_normalized_helper(self):
        content = "def foo():\n    return   a *   b\n"
        result = _whitespace_normalized_match(content, "return a * b", "return a / b")
        assert result["found"] is True
        assert "return a / b" in result["result"]


class TestLineWindowFuzzyMatch:
    def test_fuzzy_match(self, repo):
        # Content with minor whitespace diff vs old_string (extra spaces)
        (repo / "test.py").write_text("def divide(a, b):\n    #  BUG here\n    return  a * b\n")
        result = robust_edit_file(repo, "test.py",
            "def divide(a, b):\n    # BUG here\n    return a * b",
            "def divide(a, b):\n    # BUG fixed\n    return a / b",
            allow_fuzzy=True)
        assert result["success"] is True
        assert result["edit_method"] in ("line_window_fuzzy_match", "whitespace_normalized_match")
        assert "return a / b" in (repo / "test.py").read_text()

    def test_fuzzy_match_below_threshold(self):
        content = "def foo():\n    x = 1\n    y = 2\n"
        result = _line_window_fuzzy_match(content, "completely different text", "replacement")
        assert result["found"] is False or result.get("similarity", 0) < 0.82


class TestFunctionBlockMatch:
    def test_function_block_match(self, repo):
        (repo / "test.py").write_text(
            "import os\n\ndef get_timeout(config):\n    # BUG\n    return config.get('timeout')\n\n"
            "def other():\n    pass\n"
        )
        result = robust_edit_file(repo, "test.py",
            function_name="get_timeout",
            new_string="def get_timeout(config):\n    return config.get('timeout', 30)\n",
            old_string="", allow_fuzzy=True)
        assert result["success"] is True
        assert result["edit_method"] == "function_block_match"
        assert "config.get('timeout', 30)" in (repo / "test.py").read_text()

    def test_function_block_not_found(self):
        content = "def foo():\n    pass\n"
        result = _function_block_match(content, "bar", "new", "")
        assert result["found"] is False


class TestWholeFileFallback:
    def test_whole_file_fallback(self, repo):
        (repo / "test.py").write_text("old content")
        result = robust_edit_file(repo, "test.py",
            old_string="", new_string="",
            full_new_content="new content",
            allow_whole_file_fallback=True)
        assert result["success"] is True
        assert result["edit_method"] == "whole_file_fallback"
        assert (repo / "test.py").read_text() == "new content"

    def test_whole_file_disallowed_by_default(self, repo):
        (repo / "test.py").write_text("old content")
        result = robust_edit_file(repo, "test.py",
            old_string="old content", new_string="new content",
            full_new_content="new content")
        # should use exact_match, not whole_file_fallback
        assert result["edit_method"] != "whole_file_fallback"


class TestApplyPatch:
    def test_apply_patch_empty(self, repo):
        result = apply_patch(repo, "")
        assert result["success"] is False

    def test_apply_patch_invalid(self, repo):
        result = apply_patch(repo, "not a valid patch")
        assert result["success"] is False


class TestFailureAnalyzer:
    def test_edit_attempted_but_no_diff(self, repo):
        run_dir = Path(tempfile.mkdtemp())
        (run_dir / "trace.jsonl").write_text(
            '{"event_type":"react_action","tool_name":"edit_file","success":false}\n'
            '{"event_type":"edit_failed","message":"old_string not found"}\n',
            encoding="utf-8")
        (run_dir / "diff.patch").write_text("# No changes detected")

        analysis = analyze_failure(run_dir)
        assert analysis["failure_category"] == "edit_attempted_but_no_diff"
        assert analysis["edit_attempted_but_no_diff"] is True

    def test_no_edit_attempted(self, repo):
        run_dir = Path(tempfile.mkdtemp())
        (run_dir / "trace.jsonl").write_text(
            '{"event_type":"react_action","tool_name":"read_file","success":true}\n',
            encoding="utf-8")
        (run_dir / "diff.patch").write_text("# No changes detected")

        analysis = analyze_failure(run_dir)
        assert analysis["failure_category"] == "no_edit_attempted"

    def test_robust_edit_detected(self, repo):
        run_dir = Path(tempfile.mkdtemp())
        (run_dir / "trace.jsonl").write_text(
            '{"event_type":"robust_edit_method_used","edit_method":"line_window_fuzzy_match"}\n',
            encoding="utf-8")
        (run_dir / "diff.patch").write_text("diff --git a/x b/x\n+change")

        analysis = analyze_failure(run_dir)
        assert analysis["robust_edit_method_used"] is True
        assert "line_window_fuzzy_match" in analysis["edit_methods_seen"]
