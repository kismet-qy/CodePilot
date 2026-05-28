"""Tests for StrategyRunner v0.2.1."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.core.strategy_runner import StrategyRunner
from codepilot.llm.client import LLMClient
from codepilot.trace.logger import TraceLogger


@pytest.fixture
def repo_path():
    p = Path(tempfile.mkdtemp())
    (p / "test.py").write_text("def test_ok(): assert True")
    return p


class TestStrategyRunner:
    def test_naive_mode_selects_naive_strategy(self, repo_path):
        runner = StrategyRunner(
            repo_path=repo_path, task_prompt="Fix bug", test_command="pytest",
            task_id="test_1", mode="naive", mock_llm=True,
        )
        result = runner.run()
        assert result["mode"] == "naive"

    def test_react_mode_selects_react_strategy(self, repo_path):
        runner = StrategyRunner(
            repo_path=repo_path, task_prompt="Fix bug", test_command="pytest",
            task_id="test_2", mode="react", mock_llm=True,
        )
        result = runner.run()
        assert result["mode"] == "react"

    def test_react_skill_mode_selects_react_skill_strategy(self, repo_path):
        runner = StrategyRunner(
            repo_path=repo_path, task_prompt="Fix bug", test_command="pytest",
            task_id="test_3", mode="react-skill", mock_llm=True,
        )
        result = runner.run()
        assert result["mode"] == "react-skill"

    def test_multi_agent_mode_selects_multi_agent_strategy(self, repo_path):
        runner = StrategyRunner(
            repo_path=repo_path, task_prompt="Fix bug", test_command="pytest",
            task_id="test_4", mode="multi-agent", mock_llm=True,
        )
        result = runner.run()
        assert result["mode"] == "multi-agent"

    def test_strategy_trace_events_written(self, repo_path):
        trace = TraceLogger(Path(tempfile.mkdtemp()) / "trace.jsonl")
        runner = StrategyRunner(
            repo_path=repo_path, task_prompt="Fix bug", test_command="pytest",
            task_id="test_5", mode="naive", mock_llm=True, trace_logger=trace,
        )
        runner.run()
        events = trace.read_all()
        event_types = {e["event_type"] for e in events}
        assert "strategy_selected" in event_types
        assert "strategy_started" in event_types

    def test_mock_llm_creates_mock_client(self, repo_path):
        runner = StrategyRunner(
            repo_path=repo_path, task_prompt="Fix bug", test_command="pytest",
            task_id="test_6", mode="react", mock_llm=True,
        )
        assert runner.llm_client.mock_llm is True

    def test_real_llm_uses_provided_model(self, repo_path):
        runner = StrategyRunner(
            repo_path=repo_path, task_prompt="Fix bug", test_command="pytest",
            task_id="test_7", mode="react", mock_llm=False,
            model="gpt-4o", base_url="https://example.com", api_key="sk-test",
        )
        assert runner.llm_client.model == "gpt-4o"
