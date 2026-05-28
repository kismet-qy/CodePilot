"""Tests for PathGuard workspace boundary enforcement."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from codepilot.guard.path_guard import PathGuard


def test_inside_workspace_allowed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        guard = PathGuard(Path(tmp))
        (Path(tmp) / "foo.py").write_text("x")
        result = guard.check("foo.py", operation="write")
        assert result["allowed"] is True


def test_outside_workspace_rejected() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        guard = PathGuard(Path(tmp))
        result = guard.check("/etc/passwd", operation="read")
        assert result["allowed"] is False


def test_parent_directory_escape_rejected() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        guard = PathGuard(Path(tmp))
        result = guard.check("../../../etc/passwd", operation="read")
        assert result["allowed"] is False


def test_sensitive_env_file_read_allowed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        guard = PathGuard(Path(tmp))
        (Path(tmp) / ".env").write_text("SECRET=1")
        # Reading .env inside workspace is allowed (but with warning)
        result = guard.check(".env", operation="read")
        assert result["allowed"] is True


def test_list_operation_allowed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        guard = PathGuard(Path(tmp))
        result = guard.check(".", operation="list")
        assert result["allowed"] is True
