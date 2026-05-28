"""Tests for Patch Intent Engine v0.2.1."""
import pytest
from pathlib import Path
import tempfile

from codepilot.tools.patch_intent import (
    PatchIntent, PatchResult, apply_patch_intent, parse_patch_intent_from_llm,
)
from codepilot.eval.failure_analyzer import analyze_failure


@pytest.fixture
def repo():
    return Path(tempfile.mkdtemp())


class TestReplaceFunction:
    def test_replace_function_success(self, repo):
        (repo / "test.py").write_text(
            "import os\n\n"
            "def parse_user(data):\n"
            "    return data['name']\n\n"
            "def other():\n"
            "    pass\n"
        )
        intent = PatchIntent(
            operation="replace_function", path="test.py",
            function_name="parse_user",
            new_code="def parse_user(data):\n    return data.get('name', 'unknown')\n",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is True
        assert result.operation == "replace_function"
        assert "data.get('name'" in (repo / "test.py").read_text()
        assert "def other" in (repo / "test.py").read_text()  # rest preserved

    def test_replace_function_not_found(self, repo):
        (repo / "test.py").write_text("def foo():\n    pass\n")
        intent = PatchIntent(
            operation="replace_function", path="test.py",
            function_name="bar",
            new_code="def bar():\n    pass\n",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is False
        assert "not found" in result.message

    def test_replace_function_syntax_error_rollback(self, repo):
        (repo / "test.py").write_text("def foo():\n    pass\n")
        intent = PatchIntent(
            operation="replace_function", path="test.py",
            function_name="foo",
            new_code="def foo():\ninvalid python!!!\n",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is False
        # File should be unchanged (rollback)
        assert (repo / "test.py").read_text() == "def foo():\n    pass\n"

    def test_replace_function_not_python(self, repo):
        (repo / "test.txt").write_text("not python")
        intent = PatchIntent(
            operation="replace_function", path="test.txt",
            function_name="foo", new_code="x",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is False


class TestReplaceLines:
    def test_replace_lines_success(self, repo):
        (repo / "test.py").write_text("line1\nline2\nline3\nline4\n")
        intent = PatchIntent(
            operation="replace_lines", path="test.py",
            start_line=2, end_line=3,
            new_code="new2\nnew3",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is True
        content = (repo / "test.py").read_text()
        assert "new2" in content
        assert "line1" in content
        assert "line4" in content

    def test_replace_lines_invalid_range(self, repo):
        (repo / "test.py").write_text("a\nb\n")
        intent = PatchIntent(
            operation="replace_lines", path="test.py",
            start_line=5, end_line=6,
            new_code="x",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is False

    def test_replace_lines_syntax_error(self, repo):
        (repo / "test.py").write_text("def foo():\n    pass\n")
        intent = PatchIntent(
            operation="replace_lines", path="test.py",
            start_line=1, end_line=2,
            new_code="invalid python !!!",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is False


class TestApplyPatch:
    def test_apply_patch_empty(self, repo):
        intent = PatchIntent(operation="apply_unified_diff", path=".", patch_text="")
        result = apply_patch_intent(repo, intent)
        assert result.success is False


class TestParsePatchIntent:
    def test_parse_json(self):
        content = '{"operation": "replace_function", "path": "test.py", "function_name": "foo", "new_function_code": "def foo(): pass"}'
        intent = parse_patch_intent_from_llm(content)
        assert intent is not None
        assert intent.operation == "replace_function"
        assert intent.function_name == "foo"

    def test_parse_markdown_json(self):
        content = 'Here is my fix:\n```json\n{"operation": "replace_function", "path": "x.py", "function_name": "bar", "new_function_code": "code"}\n```'
        intent = parse_patch_intent_from_llm(content)
        assert intent is not None
        assert intent.function_name == "bar"

    def test_parse_invalid(self):
        assert parse_patch_intent_from_llm("not json") is None


class TestPatchIntentResult:
    def test_result_defaults(self):
        r = PatchResult()
        assert r.success is False
        assert r.changed is False
        assert r.changed_files == []

    def test_intent_defaults(self):
        i = PatchIntent()
        assert i.operation == ""


class TestFailureAnalyzerPatchIntent:
    def test_patch_intent_failed_detected(self, repo):
        run_dir = Path(tempfile.mkdtemp())
        (run_dir / "trace.jsonl").write_text(
            '{"event_type":"patch_intent_generated","operation":"replace_function"}\n'
            '{"event_type":"patch_intent_failed","operation":"replace_function","error":"function not found"}\n',
            encoding="utf-8")
        (run_dir / "diff.patch").write_text("# No changes detected")

        analysis = analyze_failure(run_dir)
        assert analysis.get("patch_intents_generated", 0) == 1
        assert analysis.get("patch_intents_failed", 0) == 1

    def test_no_patch_intent_suggestion(self, repo):
        run_dir = Path(tempfile.mkdtemp())
        (run_dir / "trace.jsonl").write_text(
            '{"event_type":"react_action","tool_name":"edit_file","success":false}\n'
            '{"event_type":"edit_failed","message":"old_string not found"}\n',
            encoding="utf-8")
        (run_dir / "diff.patch").write_text("# No changes detected")

        analysis = analyze_failure(run_dir)
        # Should suggest using patch intent
        has_suggestion = any("patch intent" in e or "replace_function" in e
                           for e in analysis.get("evidence", []))
        assert has_suggestion or "edit_attempted_but_no_diff" in analysis.get("failure_category", "")
