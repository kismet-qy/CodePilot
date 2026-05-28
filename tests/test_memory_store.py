"""Tests for MemoryStore persistent repo memory."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from codepilot.memory.memory_store import MemoryStore


def test_memory_created_on_save() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        store = MemoryStore(Path(tmp))
        store.save({"tech_stack": ["python"]})
        assert store.memory_path.exists()
        loaded = store.load()
        assert loaded is not None
        assert loaded["tech_stack"] == ["python"]


def test_past_tasks_appended() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        store = MemoryStore(Path(tmp))
        store.save({"past_tasks": ["t1", "t2"]})
        # Simulate append
        data = store.load()
        assert data is not None
        data["past_tasks"].append("t3")
        store.save(data)
        loaded = store.load()
        assert loaded is not None
        assert loaded["past_tasks"] == ["t1", "t2", "t3"]


def test_test_command_saved() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        store = MemoryStore(Path(tmp))
        store.save({"test_command": "pytest"})
        loaded = store.load()
        assert loaded is not None
        assert loaded["test_command"] == "pytest"


def test_load_returns_none_for_missing() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        store = MemoryStore(Path(tmp))
        result = store.load()
        assert result is None


def test_summarize_returns_string() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        store = MemoryStore(Path(tmp))
        store.save({"tech_stack": ["python"], "test_command": "pytest"})
        summary = store.summarize()
        assert "python" in summary
        assert "pytest" in summary
