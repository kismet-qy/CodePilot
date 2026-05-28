"""Tests for CLI app with verbose flag."""
import subprocess
import sys


def test_cli_without_verbose():
    result = subprocess.run(
        [sys.executable, "cli_app.py", "--name", "Test"],
        capture_output=True, text=True, cwd=".",
    )
    assert "Hello, Test!" in result.stdout


def test_cli_with_verbose():
    result = subprocess.run(
        [sys.executable, "cli_app.py", "--name", "Test", "--verbose"],
        capture_output=True, text=True, cwd=".",
    )
    assert "Hello, Test!" in result.stdout
    # With verbose, should also print timestamp/detail info
    assert len(result.stdout.strip().split("\n")) >= 2, (
        "Verbose mode should output more than just the greeting"
    )
