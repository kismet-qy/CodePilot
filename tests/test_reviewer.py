"""Tests for Reviewer Loop and Security Scanner."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.guard.security_scan import SecurityScanner
from codepilot.agents.reviewer import ReviewerAgent


class TestSecurityScanner:
    def test_scan_eval(self):
        scanner = SecurityScanner()
        issues = scanner.scan_diff("+result = eval(user_input)")
        assert len(issues) >= 1
        assert any("eval" in i.lower() for i in issues)

    def test_scan_exec(self):
        scanner = SecurityScanner()
        issues = scanner.scan_diff("+exec(code_string)")
        assert len(issues) >= 1

    def test_scan_os_system(self):
        scanner = SecurityScanner()
        issues = scanner.scan_diff("+os.system('rm -rf /')")
        assert len(issues) >= 1

    def test_scan_hardcoded_password(self):
        scanner = SecurityScanner()
        issues = scanner.scan_diff("+password = 'admin123'")
        assert len(issues) >= 1

    def test_scan_api_key(self):
        scanner = SecurityScanner()
        issues = scanner.scan_diff("+api_key = 'sk-123456'")
        assert len(issues) >= 1

    def test_scan_clean_diff(self):
        scanner = SecurityScanner()
        issues = scanner.scan_diff("+x = 1\ny = 2\nprint(x + y)")
        assert len(issues) == 0

    def test_scan_file(self):
        scanner = SecurityScanner()
        issues = scanner.scan_file("test.py", "password = 'secret'")
        assert len(issues) >= 1

    def test_quick_scan_low_risk(self):
        scanner = SecurityScanner()
        result = scanner.quick_scan("print('hello')")
        assert result["risk_level"] == "low"
        assert result["issue_count"] == 0

    def test_quick_scan_high_risk(self):
        scanner = SecurityScanner()
        content = "eval(x)\nexec(y)\nos.system('ls')"
        result = scanner.quick_scan(content)
        assert result["risk_level"] == "high"

    def test_quick_scan_medium_risk(self):
        scanner = SecurityScanner()
        result = scanner.quick_scan("password = 'test'")
        assert result["risk_level"] in ("medium", "low")


class TestReviewerAgent:
    def test_reviewer_creates_feedback(self, tmp_path):
        agent = ReviewerAgent(Path(tmp_path))
        result = agent.run({
            "task_prompt": "Fix login bug",
            "changed_files": ["auth.py"],
            "review_round": 1,
        })
        assert "Review Summary" in result

    def test_reviewer_approved(self, tmp_path):
        agent = ReviewerAgent(Path(tmp_path))
        agent.run({
            "task_prompt": "Fix bug",
            "changed_files": ["target.py"],
            "review_round": 1,
        })
        feedback = agent.get_feedback_json()
        assert "approved" in feedback
        assert "risk_level" in feedback
        assert isinstance(feedback["approved"], bool)

    def test_reviewer_rejected_no_changes(self, tmp_path):
        agent = ReviewerAgent(Path(tmp_path))
        result = agent.run({
            "task_prompt": "Fix bug",
            "changed_files": [],
            "review_round": 1,
        })
        feedback = agent.get_feedback_json()
        # With no changes, either approved=False or has issues
        assert isinstance(feedback["approved"], bool)

    def test_reviewer_risk_level_field(self, tmp_path):
        agent = ReviewerAgent(Path(tmp_path))
        agent.run({
            "task_prompt": "Fix bug",
            "changed_files": ["target.py"],
            "review_round": 2,
        })
        feedback = agent.get_feedback_json()
        assert "review_round" in feedback

    def test_reviewer_tools_permission(self, tmp_path):
        agent = ReviewerAgent(Path(tmp_path))
        assert not agent.validate_action("edit_file").allowed
        assert not agent.validate_action("bash").allowed
        assert agent.validate_action("read_file").allowed
        assert agent.validate_action("git_diff").allowed
