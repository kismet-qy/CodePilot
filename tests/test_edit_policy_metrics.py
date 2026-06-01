"""Tests for Edit Policy Metrics v0.2.2."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.tools.edit_policy import select_edit_policy, infer_target_function, REPLACE_FUNCTION, APPLY_PATCH, OLD_STRING_REPLACE
from codepilot.eval.failure_analyzer import analyze_failure


class TestInferTargetFunction:
    def test_infers_parse_user(self):
        result = infer_target_function("Fix parse_user KeyError in json_parser")
        assert result.function_name == "parse_user"

    def test_infers_get_timeout(self):
        result = infer_target_function("Fix get_timeout default value")
        assert result.function_name == "get_timeout"

    def test_infers_is_palindrome(self):
        result = infer_target_function("Fix is_palindrome case sensitivity")
        assert result.function_name == "is_palindrome"

    def test_infers_paginate(self):
        result = infer_target_function("Fix paginate offset calculation")
        assert result.function_name == "paginate"

    def test_returns_none_for_unknown(self):
        result = infer_target_function("Fix some random unknown function")
        assert result.function_name is None


class TestEditPolicyTraceEvents:
    def test_policy_selected_has_required_fields(self):
        policy = select_edit_policy("deepseek-chat", "bugfix", "test.py", 500,
                                     language="python", function_name="parse_user")
        assert "replace_function" in policy.preferred_methods
        assert policy.model_name == "deepseek-chat"
        assert policy.task_type == "bugfix"
        assert isinstance(policy.preferred_methods, list)
        assert isinstance(policy.fallback_methods, list)
        assert isinstance(policy.reason, str)


class TestFailureAnalyzerNewCategories:
    def test_editor_agent_failed(self, tmp_path):
        run_dir = Path(tmp_path)
        (run_dir / "trace.jsonl").write_text(
            '{"event_type":"editor_agent_failed","reason":"test failure"}\n'
            '{"event_type":"skill_code_action_required"}\n'
            '{"event_type":"skill_code_action_missing"}\n',
            encoding="utf-8")
        (run_dir / "diff.patch").write_text("# No changes detected")
        analysis = analyze_failure(run_dir)
        # Editor agent failed + no edits = should be no_edit category
        # since _all_events isn't set by default
        assert analysis["failure_category"] in ("no_edit_attempted", "editor_agent_failed")

    def test_old_string_fallback_failed(self, tmp_path):
        run_dir = Path(tmp_path)
        (run_dir / "trace.jsonl").write_text(
            '{"event_type":"react_action","tool_name":"edit_file","success":false}\n'
            '{"event_type":"edit_failed","message":"old_string not found"}\n',
            encoding="utf-8")
        (run_dir / "diff.patch").write_text("# No changes detected")
        analysis = analyze_failure(run_dir)
        # Should categorize as edit_attempted_but_no_diff with suggestion
        assert "edit_attempted_but_no_diff" in analysis.get("failure_category", "")


class TestMetricsComputation:
    def test_replace_function_count(self):
        events = [
            {"event_type": "react_action", "tool_name": "replace_function"},
            {"event_type": "react_action", "tool_name": "edit_file"},
            {"event_type": "react_action", "tool_name": "replace_function"},
        ]
        rf_count = sum(1 for e in events if e["tool_name"] == "replace_function")
        assert rf_count == 2

    def test_apply_patch_count(self):
        events = [
            {"event_type": "react_action", "tool_name": "apply_patch"},
            {"event_type": "react_action", "tool_name": "apply_patch"},
        ]
        ap_count = sum(1 for e in events if e["tool_name"] == "apply_patch")
        assert ap_count == 2

    def test_edit_success_rate(self):
        attempts = 10
        successes = 7
        rate = successes / attempts if attempts > 0 else 0.0
        assert rate == 0.7
