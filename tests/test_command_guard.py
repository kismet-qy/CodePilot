"""Tests for CommandGuard risk classification."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from codepilot.guard.command_guard import CommandGuard


guard = CommandGuard()


def test_pytest_allowed() -> None:
    result = guard.check("pytest")
    assert result["allowed"] is True
    assert result["risk_level"] == "low"


def test_git_diff_allowed() -> None:
    result = guard.check("git diff")
    assert result["allowed"] is True
    assert result["risk_level"] == "low"


def test_git_status_allowed() -> None:
    result = guard.check("git status")
    assert result["allowed"] is True
    assert result["risk_level"] == "low"


def test_rm_rf_blocked() -> None:
    result = guard.check("rm -rf /tmp/foo")
    assert result["allowed"] is False
    assert result["risk_level"] == "high"


def test_cat_env_blocked() -> None:
    result = guard.check("cat .env")
    assert result["allowed"] is False
    assert result["risk_level"] == "high"


def test_git_reset_hard_blocked() -> None:
    result = guard.check("git reset --hard HEAD")
    assert result["allowed"] is False
    assert result["risk_level"] == "high"


def test_sudo_blocked() -> None:
    result = guard.check("sudo rm something")
    assert result["allowed"] is False
    assert result["risk_level"] == "high"


def test_curl_blocked() -> None:
    result = guard.check("curl http://example.com")
    assert result["allowed"] is False
    assert result["risk_level"] == "high"


def test_pip_install_medium_risk() -> None:
    result = guard.check("pip install requests")
    assert result["allowed"] is True
    assert result["risk_level"] == "medium"


def test_git_add_medium_risk() -> None:
    result = guard.check("git add -A")
    assert result["allowed"] is True
    assert result["risk_level"] == "medium"


def test_unknown_command_low_risk() -> None:
    result = guard.check("echo hello")
    # Echo is not in any list, defaults to low risk allowed
    assert result["risk_level"] == "low"
