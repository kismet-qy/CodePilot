"""Tests for react_skill + EditorAgent integration."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.core.strategy_runner import StrategyRunner
from codepilot.trace.logger import TraceLogger


class TestReactSkillEditorIntegration:
    def test_editor_agent_started_in_trace(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "json_parser.py").write_text(
            'import json\n\ndef parse_user(json_text: str) -> dict:\n'
            '    data = json.loads(json_text)\n'
            '    return {"name": data["name"], "age": data.get("age", 0)}\n'
        )
        (repo / "test_json_parser.py").write_text("def test_parse(): pass")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix parse_user KeyError in json_parser",
            test_command="pytest", task_id="test_ed", mode="react-skill",
            mock_llm=True, trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        runner.run()

        events = trace.read_all()
        event_types = {e["event_type"] for e in events}
        assert "editor_agent_started" in event_types, f"Missing editor_agent_started, got: {event_types}"
        assert "editor_agent_patch_intent_generated" in event_types
        assert "patch_intent_applied" in event_types or "edit_policy_fallback_used" in event_types

    def test_code_action_taken_when_editor_succeeds(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "json_parser.py").write_text(
            'import json\n\ndef parse_user(json_text: str) -> dict:\n'
            '    data = json.loads(json_text)\n'
            '    return {"name": data["name"], "age": data.get("age", 0)}\n'
        )
        (repo / "test_json_parser.py").write_text("def test_parse(): pass")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix parse_user KeyError",
            test_command="pytest", task_id="test_cat", mode="react-skill",
            mock_llm=True, trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        result = runner.run()
        assert result.get("code_action_required") is True, f"code_action_required should be True, got {result}"

        events = trace.read_all()
        has_taken = any("skill_code_action_taken" in e["event_type"] for e in events)
        has_patch = any("patch_intent_applied" in e["event_type"] for e in events)
        assert has_taken or has_patch, "Expected skill_code_action_taken or patch_intent_applied in trace"

    def test_target_function_inferred_for_known_function(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "json_parser.py").write_text("def parse_user(data): pass\n")
        (repo / "test.py").write_text("def test(): pass")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix parse_user bug",
            test_command="pytest", task_id="test_tfi", mode="react-skill",
            mock_llm=True, trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        runner.run()
        events = trace.read_all()
        inferred = [e for e in events if e["event_type"] == "target_function_inferred"]
        assert len(inferred) > 0, "Expected target_function_inferred in trace"

    def test_edit_policy_selected_in_trace(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "json_parser.py").write_text("def parse_user(data): pass\n")
        (repo / "test.py").write_text("def test(): pass")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix parse_user bug",
            test_command="pytest", task_id="test_eps", mode="react-skill",
            mock_llm=True, trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        runner.run()
        events = trace.read_all()
        eps = [e for e in events if e["event_type"] == "edit_policy_selected"]
        assert len(eps) > 0
        assert "preferred_methods" in eps[0]

    def test_skill_action_contract_created(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "json_parser.py").write_text("def parse_user(data): pass\n")
        (repo / "test.py").write_text("def test(): pass")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix parse_user KeyError",
            test_command="pytest", task_id="test_sac", mode="react-skill",
            mock_llm=True, trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        runner.run()
        events = trace.read_all()
        contract = [e for e in events if e["event_type"] == "skill_action_contract_created"]
        assert len(contract) > 0
        assert contract[0].get("code_action_required") is True

    def test_no_mock_fixer_bypass_without_editor_failure(self, tmp_path):
        """EditorAgent must fire before mock fixer can claim success."""
        repo = Path(tmp_path)
        (repo / "json_parser.py").write_text('def parse_user(data):\n    return data["name"]\n')
        (repo / "test.py").write_text("def test(): pass")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix parse_user KeyError",
            test_command="pytest", task_id="test_nobypass", mode="react-skill",
            mock_llm=True, trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        runner.run()
        events = trace.read_all()
        # Either EditorAgent started, or editor_agent_failed is recorded
        has_editor = any("editor_agent_started" in e["event_type"] for e in events)
        has_failed = any("editor_agent_failed" in e["event_type"] for e in events)
        assert has_editor or has_failed, (
            "EditorAgent must fire (or fail) before other edit mechanisms can claim success"
        )
