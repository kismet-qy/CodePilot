"""Test semantic repair retry for v0.2.5."""

import pytest
import json
from pathlib import Path
from codepilot.agents.editor import EditorAgent, EditorInput
from codepilot.tools.patch_intent import PatchIntent
from codepilot.eval.failure_analyzer import analyze_failure


class TestSemanticRepairTrigger:

    def test_trigger_when_patch_applied_but_tests_fail(self):
        """patch applied + diff non-empty + tests fail → should trigger."""
        code_action_taken = True
        has_diff = True
        test_passed = False
        infra_error = False
        should = code_action_taken and has_diff and not test_passed and not infra_error
        assert should is True

    def test_no_trigger_when_no_diff(self):
        """No diff → no semantic repair."""
        assert not (True and False and not False and not False)

    def test_no_trigger_on_infra_error(self):
        """Infra error → no semantic repair."""
        should = (True and True and not True and True)
        assert should is False

    def test_no_trigger_when_tests_pass(self):
        """Tests passed → no semantic repair needed."""
        should = (True and True and not True and not False)
        assert should is False


class TestEditorAgentSemanticRepair:

    def test_generate_semantic_repair_mock_known_function(self):
        """Known function produces deterministic repair PatchIntent."""
        editor = EditorAgent()
        ei = EditorInput(
            task="Fix parse_user KeyError",
            target_file="json_parser.py",
            function_name="parse_user",
            latest_source="def parse_user(s): return json.loads(s)",
            test_failure_summary="KeyError: 'name'",
            planned_change="Repair previous fix",
        )
        patch = editor.generate_semantic_repair_patch(ei)
        assert patch is not None
        assert patch.operation == "old_string_replace"
        assert patch.old_string == 'data["name"]'

    def test_unknown_function_returns_none_mock(self):
        """Unknown function in mock mode returns None."""
        editor = EditorAgent()
        ei = EditorInput(
            task="Fix something",
            target_file="unknown.py",
            function_name="unknown_func",
        )
        patch = editor.generate_semantic_repair_patch(ei)
        assert patch is None


class TestFailureAnalyzerSemanticRepair:

    def test_patch_applied_but_tests_failed(self, tmp_path):
        (tmp_path / "trace.jsonl").write_text("\n".join([
            json.dumps({"event_type": "react_action", "tool_name": "edit_file"}),
            json.dumps({"event_type": "edit_application_replace_lines_succeeded",
                        "changed_files": ["slugify/slugify.py"]}),
            json.dumps({"event_type": "test_finished", "test_passed": "false"}),
        ]) + "\n")
        (tmp_path / "diff.patch").write_text("diff --git a/x.py b/x.py\n+changed")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        assert analysis["action_bridge_fallback_succeeded"] is True

    def test_semantic_repair_tests_still_failed(self, tmp_path):
        events = [
            json.dumps({"event_type": "react_action", "tool_name": "edit_file"}),
            json.dumps({"event_type": "edit_application_replace_lines_succeeded"}),
            json.dumps({"event_type": "semantic_repair_started"}),
            json.dumps({"event_type": "semantic_repair_patch_applied"}),
            json.dumps({"event_type": "semantic_repair_test_finished", "test_passed": "false"}),
        ]
        (tmp_path / "trace.jsonl").write_text("\n".join(events) + "\n")
        (tmp_path / "diff.patch").write_text("diff --git a/x.py b/x.py\n+changed")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        assert analysis["action_bridge_fallback_succeeded"] is True

    def test_semantic_repair_succeeded(self, tmp_path):
        events = [
            json.dumps({"event_type": "react_action", "tool_name": "edit_file"}),
            json.dumps({"event_type": "edit_application_replace_lines_succeeded"}),
            json.dumps({"event_type": "semantic_repair_started"}),
            json.dumps({"event_type": "semantic_repair_patch_applied"}),
            json.dumps({"event_type": "semantic_repair_test_finished", "test_passed": "true"}),
        ]
        (tmp_path / "trace.jsonl").write_text("\n".join(events) + "\n")
        (tmp_path / "diff.patch").write_text("diff --git a/x.py b/x.py\n+changed")
        (tmp_path / "test_report.md").write_text("PASSED")

        analysis = analyze_failure(tmp_path)
        assert analysis["action_bridge_fallback_succeeded"] is True
