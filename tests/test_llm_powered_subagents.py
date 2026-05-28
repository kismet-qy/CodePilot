"""Tests for LLM-powered Subagents v0.2.1."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.agents.base import BaseAgent
from codepilot.agents.planner import PlannerAgent
from codepilot.agents.coder import CoderAgent
from codepilot.agents.reviewer import ReviewerAgent
from codepilot.agents.explorer import ExplorerAgent
from codepilot.agents.tester import TesterAgent
from codepilot.llm.client import LLMClient


class TestPlannerAgentLLM:
    def test_planner_mock_output_structure(self):
        agent = PlannerAgent(Path(tempfile.mkdtemp()))
        result_str = agent.run({"task_prompt": "Fix divide bug", "test_command": "pytest",
                                 "repo_path": "/tmp/repo"})
        assert "Plan" in result_str

        # Check structured output via mock response
        output = agent._mock_response("test")
        assert "plan_summary" in output
        assert "target_files" in output
        assert "risk_level" in output
        assert "need_skill" in output
        assert "need_review" in output
        assert "steps" in output
        assert isinstance(output["steps"], list)

    def test_planner_cannot_edit(self):
        agent = PlannerAgent(Path(tempfile.mkdtemp()))
        assert not agent.validate_action("edit_file").allowed
        assert not agent.validate_action("write_file").allowed
        assert not agent.validate_action("bash").allowed

    def test_planner_can_read(self):
        agent = PlannerAgent(Path(tempfile.mkdtemp()))
        assert agent.validate_action("read_file").allowed
        assert agent.validate_action("grep").allowed

    def test_planner_accepts_llm_client(self):
        llm = LLMClient(mock_llm=True)
        agent = PlannerAgent(Path(tempfile.mkdtemp()), llm_client=llm)
        assert agent._mock_llm is True
        result_str = agent.run({"task_prompt": "test", "test_command": "pytest",
                                 "repo_path": "/tmp/repo"})
        assert len(result_str) > 0


class TestCoderAgentLLM:
    def test_coder_mock_output_structure(self):
        agent = CoderAgent(Path(tempfile.mkdtemp()))
        output = agent._mock_response("test")
        assert "patch_intent" in output
        assert "target_file" in output
        assert "old_string" in output
        assert "new_string" in output
        assert "requires_test" in output

    def test_coder_cannot_bash(self):
        agent = CoderAgent(Path(tempfile.mkdtemp()))
        assert not agent.validate_action("bash").allowed

    def test_coder_can_edit(self):
        agent = CoderAgent(Path(tempfile.mkdtemp()))
        assert agent.validate_action("edit_file").allowed

    def test_coder_applies_patch_when_old_string_found(self, tmp_path):
        repo = Path(tmp_path)
        (repo / "target.py").write_text("return a * b")
        agent = CoderAgent(repo)
        agent._mock_llm = True  # force mock
        result = agent.run({
            "task_prompt": "Fix multiply bug",
            "plan": "Change * to /",
            "repo_path": repo,
        })
        assert "Coder Summary" in result

    def test_coder_accepts_llm_client(self):
        llm = LLMClient(mock_llm=True)
        agent = CoderAgent(Path(tempfile.mkdtemp()), llm_client=llm)
        assert agent._mock_llm is True


class TestReviewerAgentLLM:
    def test_reviewer_mock_output_structure(self):
        agent = ReviewerAgent(Path(tempfile.mkdtemp()))
        output = agent._mock_response("test")
        assert "approved" in output
        assert "risk_level" in output
        assert "issues" in output
        assert "required_changes" in output
        assert "review_summary" in output

    def test_reviewer_cannot_edit(self):
        agent = ReviewerAgent(Path(tempfile.mkdtemp()))
        assert not agent.validate_action("edit_file").allowed
        assert not agent.validate_action("bash").allowed

    def test_reviewer_can_read(self):
        agent = ReviewerAgent(Path(tempfile.mkdtemp()))
        assert agent.validate_action("read_file").allowed

    def test_reviewer_feedback_json(self, tmp_path):
        agent = ReviewerAgent(Path(tmp_path))
        agent.run({"task_prompt": "Fix bug", "changed_files": ["target.py"], "review_round": 1})
        feedback = agent.get_feedback_json()
        assert "approved" in feedback
        assert isinstance(feedback["approved"], bool)

    def test_reviewer_accepts_llm_client(self):
        llm = LLMClient(mock_llm=True)
        agent = ReviewerAgent(Path(tempfile.mkdtemp()), llm_client=llm)
        assert agent._mock_llm is True


class TestAgentConstructorCompatibility:
    """All agents must accept llm_client and trace_logger kwargs."""

    def test_explorer_accepts_llm_client(self):
        llm = LLMClient(mock_llm=True)
        agent = ExplorerAgent(Path(tempfile.mkdtemp()), llm_client=llm)
        assert agent.run({"task_prompt": "test", "repo_path": Path(tempfile.mkdtemp())})

    def test_tester_accepts_llm_client(self):
        llm = LLMClient(mock_llm=True)
        agent = TesterAgent(Path(tempfile.mkdtemp()), llm_client=llm)
        result = agent.run({"test_command": "echo ok", "repo_path": Path(tempfile.mkdtemp())})
        assert "Test Results" in result or "Test Error" in result
