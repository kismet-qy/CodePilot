"""Tests for replace_function validation + rollback."""
import pytest
from pathlib import Path
import tempfile

from codepilot.tools.patch_intent import (
    PatchIntent, apply_patch_intent, validate_replacement_function,
)


@pytest.fixture
def repo():
    return Path(tempfile.mkdtemp())


class TestValidateReplacementFunction:
    def test_valid_replacement_preserves_function(self):
        orig = "def parse_user(data):\n    return data['name']\n"
        new = "def parse_user(data):\n    return data.get('name', 'unknown')\n"
        result = validate_replacement_function(orig, new, "parse_user", "def")
        assert result["valid"] is True
        assert result["function_preserved"] is True
        assert result["new_function_type"] == "def"

    def test_missing_function_in_new_source(self):
        orig = "def parse_user(data):\n    return data['name']\n"
        new = "x = 1\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is False
        assert "function_signature_missing" in result["error"]

    def test_wrong_function_name(self):
        orig = "def parse_user(data):\n    return data['name']\n"
        new = "def wrong_name(data):\n    return data.get('name', 'unknown')\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is False
        assert "function_signature_missing" in result["error"]

    def test_type_mismatch_def_to_async(self):
        orig = "def parse_user(data):\n    return data['name']\n"
        new = "async def parse_user(data):\n    return data.get('name', 'unknown')\n"
        result = validate_replacement_function(orig, new, "parse_user", "def")
        assert result["valid"] is False
        assert "function_type_mismatch" in result["error"]

    def test_type_mismatch_async_to_def(self):
        orig = "async def fetch_user(uid):\n    return await db.get(uid)\n"
        new = "def fetch_user(uid):\n    return db.get(uid)\n"
        result = validate_replacement_function(orig, new, "fetch_user", "async def")
        assert result["valid"] is False
        assert "function_type_mismatch" in result["error"]

    def test_syntax_error_in_new_source(self):
        orig = "def parse_user(data):\n    return data['name']\n"
        new = "def parse_user(data):\ninvalid python!!!\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is False
        assert "syntax_check_failed" in result["error"]

    def test_function_not_in_original(self):
        orig = "x = 1\n"
        new = "def parse_user(data):\n    return data.get('name', 'unknown')\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is False


class TestReplaceFunctionValidation:
    def test_replace_success_preserves_function(self, repo):
        (repo / "test.py").write_text(
            "import json\n\ndef parse_user(data):\n    return data['name']\n\ndef other():\n    pass\n"
        )
        intent = PatchIntent(
            operation="replace_function", path="test.py",
            function_name="parse_user",
            new_code="def parse_user(data):\n    return data.get('name', 'unknown')\n",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is True
        content = (repo / "test.py").read_text()
        assert "def parse_user" in content
        assert "data.get" in content
        assert "def other" in content

    def test_no_def_signature_rejected(self, repo):
        (repo / "test.py").write_text("def parse_user(data):\n    return data['name']\n")
        intent = PatchIntent(
            operation="replace_function", path="test.py",
            function_name="parse_user",
            new_code="return data.get('name', 'unknown')\n",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is False
        assert "function_signature_missing" in result.error or "function_signature_missing" in result.message
        # File unchanged (rolled back or never written)
        content = (repo / "test.py").read_text()
        assert "data['name']" in content

    def test_wrong_name_rejected(self, repo):
        (repo / "test.py").write_text("def parse_user(data):\n    return data['name']\n")
        intent = PatchIntent(
            operation="replace_function", path="test.py",
            function_name="parse_user",
            new_code="def wrong_name(data):\n    return data.get('name', 'unknown')\n",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is False

    def test_syntax_error_rollback(self, repo):
        original = "def parse_user(data):\n    return data['name']\n"
        (repo / "test.py").write_text(original)
        intent = PatchIntent(
            operation="replace_function", path="test.py",
            function_name="parse_user",
            new_code="def parse_user(data):\ninvalid!!!\n",
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is False
        assert (repo / "test.py").read_text() == original


class TestFailureAnalyzer:
    def test_cannot_import_name_detected(self, tmp_path):
        run_dir = Path(tmp_path)
        (run_dir / "test_report.md").write_text(
            "## stderr\nImportError: cannot import name 'parse_user' from 'json_parser'\n",
            encoding="utf-8")
        (run_dir / "diff.patch").write_text("# No changes detected")
        (run_dir / "trace.jsonl").write_text(
            '{"event_type":"task_started"}\n', encoding="utf-8")
        from codepilot.eval.failure_analyzer import analyze_failure
        analysis = analyze_failure(run_dir)
        assert analysis.get("function_signature_missing") is True
