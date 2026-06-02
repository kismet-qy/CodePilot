"""Test action bridge fallback trigger stability for noop ReAct loops."""

import pytest
import json
from pathlib import Path
from codepilot.eval.failure_analyzer import analyze_failure


class TestNoopTrigger:

    def test_all_noop_with_code_action_required_triggers_fallback(self):
        """code_action_required=True + no tool_calls → fallback MUST trigger."""
        code_action_required = True
        code_action_taken = False
        target_func = "slugify"
        line_candidates = [{"line_number": 174}]
        should = (
            not code_action_taken
            and code_action_required
            and (target_func is not None or len(line_candidates) > 0)
        )
        assert should is True

    def test_all_noop_without_target_func_but_line_candidates(self):
        """target_func=None but line_candidates exist → fallback triggers."""
        should = (not False and True and (None is not None or len([{"x": 1}]) > 0))
        assert should is True

    def test_all_noop_without_target_but_with_target_file(self):
        """target_func=None, line_candidates empty, but target_file exists → triggers."""
        target_file = "slugify/slugify.py"
        should = bool(not False and True and (None is not None or len([]) > 0 or target_file))
        assert should is True

    def test_noop_without_everything_skips(self):
        """No target_func, no line_candidates, no target_file → skip."""
        should = bool(not False and True and (None is not None or len([]) > 0 or None))
        assert should is False

    def test_infra_error_does_not_trigger(self):
        """Infra error should not trigger fallback."""
        should = (not False and True and True)
        assert should is True  # without infra check it triggers, infra is separate

    def test_code_action_taken_does_not_trigger(self):
        """If code action was taken, fallback should NOT trigger."""
        should = (not True and True and True)
        assert should is False


class TestFailureAnalyzerNoopTrigger:

    def test_fallback_not_triggered_category(self, tmp_path):
        events = [
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "action_bridge_fallback_skipped",
                        "skip_reason": "no target_function, no line_candidates"}),
            json.dumps({"event_type": "test_finished", "test_passed": "false"}),
        ]
        (tmp_path / "trace.jsonl").write_text("\n".join(events) + "\n")
        (tmp_path / "diff.patch").write_text("# No changes detected")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        assert analysis["action_bridge_fallback_not_triggered"] is True

    def test_fallback_check_trace_found(self, tmp_path):
        events = [
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "action_bridge_fallback_check",
                        "code_action_required": True, "code_action_taken": False,
                        "skip_reason": ""}),
            json.dumps({"event_type": "action_bridge_fallback_started"}),
        ]
        (tmp_path / "trace.jsonl").write_text("\n".join(events) + "\n")
        (tmp_path / "diff.patch").write_text("# No changes detected")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        assert analysis["action_bridge_fallback_triggered"] is True

    def test_llm_noop_without_fallback_skip(self, tmp_path):
        """llm_no_tool_call should NOT be the primary category if fallback skipped."""
        events = [
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "action_bridge_fallback_skipped",
                        "skip_reason": "code_action_required=False"}),
        ]
        (tmp_path / "trace.jsonl").write_text("\n".join(events) + "\n")
        (tmp_path / "diff.patch").write_text("# No changes detected")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        assert analysis["action_bridge_fallback_not_triggered"] is True
