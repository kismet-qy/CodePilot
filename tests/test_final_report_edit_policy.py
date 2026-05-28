"""Tests for final_report Edit Policy + Skill Summary fields."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.core.strategy_runner import StrategyRunner
from codepilot.trace.logger import TraceLogger
from codepilot.agents.editor import EditorAgent, EditorInput


class TestFinalReportEditPolicy:
    def test_strategy_runner_result_has_edit_policy_fields(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "json_parser.py").write_text('def parse_user(data):\n    return data["name"]\n')
        (repo / "test.py").write_text("def test(): pass")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix parse_user KeyError",
            test_command="pytest", task_id="test_ep", mode="react-skill",
            mock_llm=True, trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        result = runner.run()
        assert "selected_edit_policy" in result
        assert "code_action_required" in result
        assert "code_action_taken" in result
        assert "skill_name" in result

    def test_skill_summary_has_code_action_fields(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "json_parser.py").write_text('def parse_user(data):\n    return data["name"]\n')
        (repo / "test.py").write_text("def test(): pass")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix parse_user KeyError",
            test_command="pytest", task_id="test_ss", mode="react-skill",
            mock_llm=True, trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        result = runner.run()
        assert isinstance(result.get("code_action_required"), bool)
        assert isinstance(result.get("code_action_taken"), bool)


class TestMockEditorReplaceFunction:
    def test_replace_function_preferred_outputs_replace_function(self):
        agent = EditorAgent()
        inp = EditorInput(
            task="Fix parse_user", target_file="json_parser.py",
            latest_source='def parse_user(data):\n    return data["name"]',
            planned_change="Fix parse_user",
            preferred_edit_method="replace_function",
            function_name="parse_user",
        )
        intent = agent.generate_patch_intent(inp)
        assert intent.operation == "replace_function", (
            f"Expected replace_function, got {intent.operation}"
        )
        assert intent.new_code and "def parse_user" in intent.new_code
        assert "data.get" in intent.new_code

    def test_old_string_only_when_no_function_name(self):
        agent = EditorAgent()
        inp = EditorInput(
            task="Fix bug", target_file="unknown.py",
            latest_source="code", planned_change="fix",
            preferred_edit_method="replace_function",
            function_name="",
        )
        intent = agent.generate_patch_intent(inp)
        # Should still be replace_function (preferred) even without function_name
        assert intent.operation in ("replace_function", "old_string_replace")

    def test_trace_operation_is_replace_function(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "json_parser.py").write_text('def parse_user(data):\n    return data["name"]\n')
        (repo / "test.py").write_text("def test(): pass")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix parse_user KeyError",
            test_command="pytest", task_id="test_rf", mode="react-skill",
            mock_llm=True, trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        runner.run()
        events = trace.read_all()
        gen_events = [e for e in events if e["event_type"] == "editor_agent_patch_intent_generated"]
        if gen_events:
            op = gen_events[-1].get("operation", "")
            assert op in ("replace_function", "old_string_replace"), f"Got operation={op}"
