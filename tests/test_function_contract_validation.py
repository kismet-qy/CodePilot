"""Tests for Function Contract Validation."""
import pytest
from pathlib import Path
import tempfile

from codepilot.tools.patch_intent import (
    PatchIntent, apply_patch_intent, validate_replacement_function,
    extract_function_signature, extract_function_calls, extract_return_dict_keys,
)


@pytest.fixture
def repo():
    return Path(tempfile.mkdtemp())


class TestExtractSignature:
    def test_basic_signature(self):
        sig = extract_function_signature(
            "def parse_user(json_text: str) -> dict:\n    pass\n", "parse_user")
        assert sig["name"] == "parse_user"
        assert sig["args"] == ["json_text"]
        assert sig["arg_count"] == 1
        assert "dict" in sig["returns"]


class TestExtractCalls:
    def test_extract_json_loads(self):
        calls = extract_function_calls(
            "def f(data):\n    import json\n    x = json.loads(data)\n    return x\n", "f")
        assert "json.loads" in calls

    def test_extract_get_call(self):
        calls = extract_function_calls(
            "def f(d):\n    return d.get('name')\n", "f")
        assert "d.get" in calls


class TestExtractReturnKeys:
    def test_extract_keys(self):
        keys = extract_return_dict_keys(
            'def f():\n    return {"name": "x", "age": 1}\n', "f")
        assert keys == {"name", "age"}

    def test_no_dict_return(self):
        keys = extract_return_dict_keys(
            "def f():\n    return 42\n", "f")
        assert keys == set()


class TestValidateSignature:
    def test_same_signature_passes(self, repo):
        orig = "def parse_user(json_text: str) -> dict:\n    import json\n    data = json.loads(json_text)\n    return {'name': data['name'], 'age': data['age']}\n"
        new = "def parse_user(json_text: str) -> dict:\n    import json\n    data = json.loads(json_text)\n    return {'name': data.get('name', 'unknown'), 'age': data.get('age', 0)}\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is True
        assert result["signature_preserved"] is True

    def test_arg_name_changed_rejected(self):
        # json_text → data
        orig = "def parse_user(json_text: str) -> dict:\n    return {'name': json_text}\n"
        new = "def parse_user(data):\n    return {'name': data}\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is False
        assert "function_signature_changed" in result["error"]

    def test_arg_count_changed_rejected(self):
        orig = "def parse_user(json_text: str) -> dict:\n    return {'name': json_text}\n"
        new = "def parse_user(json_text: str, extra: int) -> dict:\n    return {'name': json_text}\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is False
        assert "function_args_changed" in result["error"]


class TestValidateCriticalCalls:
    def test_json_loads_removed_rejected(self):
        orig = "def parse_user(json_text):\n    import json\n    data = json.loads(json_text)\n    return {'name': data['name']}\n"
        new = "def parse_user(json_text):\n    return {'name': json_text}\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is False
        assert "critical_call_removed" in result["error"]


class TestValidateReturnKeys:
    def test_age_key_removed_rejected(self):
        orig = "def parse_user(json_text):\n    return {'name': 'x', 'age': 30}\n"
        new = "def parse_user(json_text):\n    return {'name': 'x'}\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is False
        assert "return_keys_removed" in result["error"]

    def test_new_key_added_allowed(self):
        orig = "def parse_user(json_text):\n    return {'name': 'x'}\n"
        new = "def parse_user(json_text):\n    return {'name': 'x', 'age': 30}\n"
        result = validate_replacement_function(orig, new, "parse_user")
        assert result["valid"] is True


class TestReplaceFunctionIntegration:
    def test_bad_patch_rejected_and_rolled_back(self, repo):
        # The infamous parse_user(data) bad patch
        original = (
            'import json\n\n'
            'def parse_user(json_text: str) -> dict:\n'
            '    """Parse a JSON user object."""\n'
            '    data = json.loads(json_text)\n'
            '    return {"name": data["name"], "age": data.get("age", 0)}\n'
        )
        (repo / "json_parser.py").write_text(original)
        bad_code = (
            'def parse_user(data):\n'
            '    name = data.get("name", "unknown")\n'
            '    return {"name": name}\n'
        )
        intent = PatchIntent(
            operation="replace_function", path="json_parser.py",
            function_name="parse_user", new_code=bad_code,
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is False, f"Bad patch should be rejected, got {result.message}"
        # File should be unchanged
        assert (repo / "json_parser.py").read_text() == original

    def test_good_patch_accepted(self, repo):
        original = (
            'import json\n\n'
            'def parse_user(json_text: str) -> dict:\n'
            '    data = json.loads(json_text)\n'
            '    return {"name": data["name"], "age": data.get("age", 0)}\n'
        )
        (repo / "json_parser.py").write_text(original)
        good_code = (
            'def parse_user(json_text: str) -> dict:\n'
            '    """Parse a JSON user object, defaulting missing name to unknown."""\n'
            '    import json\n'
            '    data = json.loads(json_text)\n'
            '    return {"name": data.get("name", "unknown"), "age": data.get("age", 0)}\n'
        )
        intent = PatchIntent(
            operation="replace_function", path="json_parser.py",
            function_name="parse_user", new_code=good_code,
        )
        result = apply_patch_intent(repo, intent)
        assert result.success is True


class TestFailureAnalyzer:
    def test_attribute_error_str_no_get(self, tmp_path):
        run_dir = Path(tmp_path)
        (run_dir / "test_report.md").write_text(
            "## stderr\nAttributeError: 'str' object has no attribute 'get'\n",
            encoding="utf-8")
        (run_dir / "diff.patch").write_text("diff --git a/x b/x\n-def parse_user(json_text)\n+def parse_user(data)\n")
        (run_dir / "trace.jsonl").write_text('{"event_type":"task_started"}\n', encoding="utf-8")
        from codepilot.eval.failure_analyzer import analyze_failure
        analysis = analyze_failure(run_dir)
        assert analysis.get("function_signature_changed") is True
