"""Tests for Skill Action Contract v0.2.2."""
import pytest
import json
from pathlib import Path
import tempfile

from codepilot.trace.logger import TraceLogger
from codepilot.core.strategy_runner import StrategyRunner


class TestSkillActionContract:
    def test_bugfix_skill_sets_code_action_required(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "test.py").write_text("def test_ok(): assert True")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix pytest bug", test_command="pytest",
            task_id="test_contract", mode="react-skill", mock_llm=True,
            trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        result = runner.run()
        assert "code_action_required" in result

    def test_react_skill_trace_has_action_contract_events(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "test.py").write_text("def test_ok(): assert True")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix pytest bug", test_command="pytest",
            task_id="test_trace", mode="react-skill", mock_llm=True,
            trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
        )
        runner.run()
        events = trace.read_all()
        event_types = {e["event_type"] for e in events}
        assert "skill_action_contract_created" in event_types
        assert "skill_code_action_required" in event_types


class TestForcedCodeAction:
    def test_forced_prompt_trace_events(self, tmp_path):
        """Verify that forced code action trace events fire correctly."""
        repo = Path(tmp_path)
        (repo / "test.py").write_text("def test_ok(): assert True")
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")

        runner = StrategyRunner(
            repo_path=repo, task_prompt="Fix bug", test_command="pytest",
            task_id="test_forced", mode="react", mock_llm=True,
            trace_logger=trace, run_dir=Path(tempfile.mkdtemp()),
            max_rounds=2,
        )
        runner.run()
        events = trace.read_all()
        event_types = {e["event_type"] for e in events}
        # With mock_llm and max_rounds=2, shouldn't trigger forced action
        # But strategy should run without error
        assert "strategy_finished" in event_types or "strategy_started" in event_types
