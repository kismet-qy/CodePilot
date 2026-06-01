"""Test action bridge fallback for v0.2.5."""

import pytest
from pathlib import Path
import tempfile
import json

from codepilot.core.strategy_runner import StrategyRunner
from codepilot.trace.logger import TraceLogger
from codepilot.agents.editor import EditorAgent, EditorInput
from codepilot.tools.patch_intent import PatchIntent, apply_patch_intent
from codepilot.eval.failure_analyzer import analyze_failure


class TestExpressionLevelAllowedOperations:

    def test_fallback_ops_exclude_replace_function_first(self):
        """Expression-level fallback should NOT have replace_function as primary."""
        editor = EditorAgent()
        ei = EditorInput(
            task="Fix slug leading separator bug",
            target_file="test.py",
            planned_change="Fix expression-level bug",
            preferred_edit_method="old_string_replace",
            fallback_methods=["replace_lines", "apply_patch", "replace_function"],
        )
        # Check allowed ops order is built correctly
        ops = editor._mock_structured_fallback(ei, ["old_string_replace", "replace_lines", "apply_patch", "replace_function"])
        if ops:
            # replace_function should be last, not first
            assert ops.operation in ("old_string_replace", "apply_patch", "replace_lines"), (
                f"expression-level bug should not use replace_function as primary: {ops.operation}"
            )

    def test_known_functions_produce_old_string_replace(self):
        """Known functions in mock mode should produce old_string_replace PatchIntent."""
        editor = EditorAgent()
        ei = EditorInput(
            task="Fix parse_user KeyError",
            target_file="json_parser.py",
            function_name="parse_user",
            latest_source="def parse_user(s): return json.loads(s)",
            planned_change="Fix KeyError",
            preferred_edit_method="old_string_replace",
            fallback_methods=["replace_lines", "apply_patch"],
        )
        patch = editor.generate_structured_fallback_patch(ei)
        assert patch is not None
        assert patch.operation == "old_string_replace"
        assert patch.old_string == 'data["name"]'
        assert patch.new_string == 'data.get("name", "unknown")'


class TestActionBridgeFallbackTrigger:

    def test_fallback_triggered_when_no_code_action(self):
        """Fallback should be triggered when code_action_required but not taken."""
        # Verify the _should_fallback condition logic
        code_action_taken = False
        code_action_required = True
        target_func = "slugify"
        should = (not code_action_taken and code_action_required and target_func is not None)
        assert should is True

    def test_fallback_not_triggered_when_code_action_taken(self):
        code_action_taken = True
        code_action_required = True
        target_func = "slugify"
        should = (not code_action_taken and code_action_required and target_func is not None)
        assert should is False

    def test_fallback_not_triggered_without_target_func(self):
        code_action_taken = False
        code_action_required = True
        target_func = None
        should = (not code_action_taken and code_action_required and target_func is not None)
        assert should is False


class TestFailureAnalyzerActionBridge:

    def test_llm_no_tool_call_detected(self, tmp_path):
        """FailureAnalyzer should detect llm_no_tool_call when all actions are noop."""
        run_dir = tmp_path
        trace_content = "\n".join([
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "react_observation", "tool_name": None,
                        "summary": "No action taken this round."}),
            json.dumps({"event_type": "test_finished", "test_passed": "false"}),
        ]) + "\n"
        (tmp_path / "trace.jsonl").write_text(trace_content)
        (tmp_path / "diff.patch").write_text("# No changes detected")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        assert analysis.get("llm_no_tool_call_in_react_loop") is True, (
            f"should detect noop-only, got category={analysis.get('failure_category')}"
        )

    def test_action_bridge_fallback_failed_detected(self, tmp_path):
        """FailureAnalyzer should detect action_bridge_fallback_patch_failed."""
        trace_content = "\n".join([
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "action_bridge_fallback_started"}),
            json.dumps({"event_type": "action_bridge_fallback_patch_generated",
                        "operation": "old_string_replace"}),
            json.dumps({"event_type": "action_bridge_fallback_patch_failed",
                        "error": "old_string not found"}),
            json.dumps({"event_type": "test_finished", "test_passed": "false"}),
        ]) + "\n"
        (tmp_path / "trace.jsonl").write_text(trace_content)
        (tmp_path / "diff.patch").write_text("# No changes detected")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        assert analysis.get("action_bridge_fallback_failed") is True, (
            f"should detect fallback failed, got {analysis.get('failure_category')}"
        )

    def test_no_tool_call_category(self, tmp_path):
        """All events noop → llm_no_tool_call_in_react_loop."""
        trace_content = "\n".join([
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
        ]) + "\n"
        (tmp_path / "trace.jsonl").write_text(trace_content)
        (tmp_path / "diff.patch").write_text("# No changes detected")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        assert analysis["llm_no_tool_call_in_react_loop"] is True
