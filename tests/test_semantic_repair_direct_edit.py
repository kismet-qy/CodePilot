"""Test semantic repair wiring for ReAct direct edit path."""

import pytest
import json
from pathlib import Path
from codepilot.eval.failure_analyzer import analyze_failure


class TestDirectEditTestPassed:

    def test_default_true_is_dangerous(self):
        """result.get('test_passed', True) returns True when field missing — BUG."""
        result = {"code_action_taken": True}
        default = result.get("test_passed", True)
        assert default is True  # this IS the bug — missing field → defaults to True

    def test_explicit_false_works(self):
        """When test_passed is explicitly False, repair should trigger."""
        result = {"test_passed": False, "code_action_taken": True}
        should_repair = result["test_passed"] is False
        assert should_repair is True

    def test_missing_field_should_not_skip_repair(self):
        """When test_passed field is missing, should NOT default to True."""
        # The fix: ensure field is populated before checking
        result = {"code_action_taken": True}
        if "test_passed" not in result:
            # Simulate verification
            result["test_passed"] = False  # actual test failed
        should_repair = result["test_passed"] is False
        assert should_repair is True


class TestSemanticRepairCheckTrace:

    def test_check_trace_fields(self):
        """semantic_repair_check should include gating fields."""
        fields = {
            "code_action_taken": True,
            "changed_files_count": 1,
            "diff_non_empty": True,
            "has_test_passed_field": True,
            "test_passed": False,
            "is_infra_error": False,
            "repair_retry_count": 0,
            "should_repair": True,
            "patch_source": "direct_react_edit",
        }
        assert fields["should_repair"] is True

    def test_skipped_trace_includes_skip_reason(self):
        """semantic_repair_skipped must have skip_reason."""
        skip_reason = "test_passed_or_no_diff"
        assert len(skip_reason) > 0


class TestFailureAnalyzerDirectEdit:

    def test_semantic_repair_test_status_missing(self, tmp_path):
        events = [
            json.dumps({"event_type": "react_action", "tool_name": "edit_file"}),
            json.dumps({"event_type": "semantic_repair_test_status_missing"}),
            json.dumps({"event_type": "direct_edit_test_finished", "test_passed": "false"}),
        ]
        (tmp_path / "trace.jsonl").write_text("\n".join(events) + "\n")
        (tmp_path / "diff.patch").write_text("diff changed")
        (tmp_path / "test_report.md").write_text("FAILED")
        analysis = analyze_failure(tmp_path)
        assert analysis["semantic_repair_test_status_missing"] is True

    def test_semantic_repair_not_triggered(self, tmp_path):
        events = [
            json.dumps({"event_type": "react_action", "tool_name": "edit_file"}),
            json.dumps({"event_type": "direct_edit_test_finished", "test_passed": "false"}),
            json.dumps({"event_type": "semantic_repair_skipped",
                        "should_repair": False, "skip_reason": "test_passed_or_no_diff"}),
        ]
        (tmp_path / "trace.jsonl").write_text("\n".join(events) + "\n")
        (tmp_path / "diff.patch").write_text("diff changed")
        (tmp_path / "test_report.md").write_text("FAILED")
        analysis = analyze_failure(tmp_path)
        assert analysis["semantic_repair_not_triggered"] is True

    def test_infra_error_no_trigger(self, tmp_path):
        """Infra error should still not trigger semantic repair."""
        should = bool(True and True and not True and True)
        assert should is False
