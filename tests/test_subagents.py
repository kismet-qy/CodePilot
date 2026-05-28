"""Tests for Subagent Lite."""
import pytest
from pathlib import Path
import tempfile

from codepilot.agents.base import BaseAgent, SubagentAction
from codepilot.agents.planner import PlannerAgent
from codepilot.agents.explorer import ExplorerAgent
from codepilot.agents.coder import CoderAgent
from codepilot.agents.tester import TesterAgent
from codepilot.agents.reviewer import ReviewerAgent
from codepilot.agents.manager import AgentManager
from codepilot.trace.logger import TraceLogger
from codepilot.guard.security_scan import SecurityScanner


@pytest.fixture
def repo_path():
    return Path(tempfile.mkdtemp())


@pytest.fixture
def trace():
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
        return TraceLogger(Path(f.name))


class TestAgentPermissions:
    def test_planner_cannot_edit(self, repo_path):
        agent = PlannerAgent(repo_path)
        result = agent.validate_action("edit_file")
        assert not result.allowed

    def test_planner_cannot_bash(self, repo_path):
        agent = PlannerAgent(repo_path)
        result = agent.validate_action("bash")
        assert not result.allowed

    def test_planner_can_read(self, repo_path):
        agent = PlannerAgent(repo_path)
        result = agent.validate_action("read_file")
        assert result.allowed

    def test_explorer_cannot_edit(self, repo_path):
        agent = ExplorerAgent(repo_path)
        assert not agent.validate_action("edit_file").allowed

    def test_explorer_can_grep(self, repo_path):
        agent = ExplorerAgent(repo_path)
        assert agent.validate_action("grep").allowed

    def test_coder_cannot_bash(self, repo_path):
        agent = CoderAgent(repo_path)
        assert not agent.validate_action("bash").allowed

    def test_coder_can_edit(self, repo_path):
        agent = CoderAgent(repo_path)
        assert agent.validate_action("edit_file").allowed

    def test_tester_cannot_edit(self, repo_path):
        agent = TesterAgent(repo_path)
        assert not agent.validate_action("edit_file").allowed

    def test_tester_can_bash(self, repo_path):
        agent = TesterAgent(repo_path)
        assert agent.validate_action("bash").allowed

    def test_reviewer_cannot_edit(self, repo_path):
        agent = ReviewerAgent(repo_path)
        assert not agent.validate_action("edit_file").allowed

    def test_reviewer_cannot_bash(self, repo_path):
        agent = ReviewerAgent(repo_path)
        assert not agent.validate_action("bash").allowed

    def test_reviewer_can_read(self, repo_path):
        agent = ReviewerAgent(repo_path)
        assert agent.validate_action("read_file").allowed


class TestPlanner:
    def test_planner_generates_plan(self, repo_path):
        agent = PlannerAgent(repo_path)
        plan = agent.run({"task_prompt": "Fix divide bug", "test_command": "pytest"})
        assert "Plan" in plan
        assert "Fix divide bug" in plan


class TestExplorer:
    def test_explorer_finds_files(self, repo_path):
        (repo_path / "test.py").write_text("x = 1")
        (repo_path / "main.py").write_text("import test")
        agent = ExplorerAgent(repo_path)
        result = agent.run({"task_prompt": "Analyze", "repo_path": repo_path})
        assert "test.py" in result
        assert "main.py" in result


class TestCoder:
    def test_coder_summary(self, repo_path):
        agent = CoderAgent(repo_path)
        result = agent.run({"task_prompt": "Fix bug", "plan": "Edit file"})
        assert "Coder Summary" in result


class TestTester:
    def test_tester_runs_pytest(self, repo_path):
        # Create a valid test file
        (repo_path / "test_sample.py").write_text("def test_ok(): assert True")
        agent = TesterAgent(repo_path)
        result = agent.run({"test_command": "python -m pytest test_sample.py -v", "repo_path": repo_path})
        assert "Test Results" in result


class TestReviewer:
    def test_reviewer_output(self, repo_path):
        agent = ReviewerAgent(repo_path)
        result = agent.run({
            "task_prompt": "Fix bug",
            "changed_files": ["target.py"],
            "review_round": 1,
        })
        assert "Review Summary" in result

    def test_reviewer_feedback_json(self, repo_path):
        agent = ReviewerAgent(repo_path)
        agent.run({"task_prompt": "Fix bug", "changed_files": [], "review_round": 1})
        feedback = agent.get_feedback_json()
        assert "approved" in feedback
        assert "risk_level" in feedback
        assert isinstance(feedback["approved"], bool)


class TestAgentManager:
    def test_manager_creates_agents(self, repo_path, trace):
        manager = AgentManager(repo_path, trace)
        assert manager.planner is not None
        assert manager.explorer is not None
        assert manager.coder is not None
        assert manager.tester is not None
        assert manager.reviewer is not None

    def test_manager_run(self, repo_path, trace):
        # Create a valid test file so tester doesn't fail completely
        (repo_path / "test_sample.py").write_text("def test_ok(): assert True")
        manager = AgentManager(repo_path, trace, max_reviewer_rounds=1)
        result = manager.run({
            "task_id": "test_1",
            "repo_path": repo_path,
            "task_prompt": "Fix bug",
            "test_command": "python -m pytest test_sample.py -v",
        })
        assert "agents_used" in result
        assert "reviewer_approved" in result
        assert len(result["agents_used"]) >= 4


class TestSecurityScanner:
    def test_scan_eval(self):
        scanner = SecurityScanner()
        issues = scanner.scan_diff("+eval(user_input)")
        assert len(issues) > 0

    def test_scan_hardcoded_password(self):
        scanner = SecurityScanner()
        issues = scanner.scan_diff("+password = 'secret123'")
        assert len(issues) > 0

    def test_scan_clean_code(self):
        scanner = SecurityScanner()
        issues = scanner.scan_diff("+x = 1\n+print('hello')")
        assert len(issues) == 0

    def test_quick_scan_safe(self):
        scanner = SecurityScanner()
        result = scanner.quick_scan("print('hello world')")
        assert result["risk_level"] == "low"

    def test_quick_scan_dangerous(self):
        scanner = SecurityScanner()
        result = scanner.quick_scan("eval(user_input)\nexec(code)\nos.system('rm -rf /')")
        assert result["risk_level"] == "high"
        assert result["issue_count"] >= 3
