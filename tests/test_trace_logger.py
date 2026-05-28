"""Tests for TraceLogger JSONL output."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from codepilot.trace.logger import TraceLogger


def test_writes_jsonl() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "trace.jsonl"
        logger = TraceLogger(log_path)
        logger.log_milestone("task_started", {"task_id": "t1"})
        logger.log_milestone("task_completed", {"task_id": "t1"})

        assert log_path.exists()
        entries = logger.read_all()
        assert len(entries) == 2


def test_fields_are_complete() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "trace.jsonl"
        logger = TraceLogger(log_path)
        logger.log_milestone("task_started", {
            "task_id": "t1",
            "repo_path": "/tmp/repo",
            "run_mode": "mock",
            "model_name": "mock",
        })

        entries = logger.read_all()
        entry = entries[0]
        assert "step_index" in entry
        assert "event_type" in entry
        assert "created_at" in entry
        assert "risk_level" in entry
        assert entry["task_id"] == "t1"


def test_step_index_increments() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "trace.jsonl"
        logger = TraceLogger(log_path)
        logger.log_milestone("a", {})
        logger.log_milestone("b", {})
        logger.log_milestone("c", {})

        entries = logger.read_all()
        steps = [e["step_index"] for e in entries]
        assert steps == [1, 2, 3]


def test_tool_call_has_context_fields() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "trace.jsonl"
        logger = TraceLogger(log_path)
        logger.log_tool_call(
            tool_name="file_edited",
            input_summary="Fix divide",
            output_summary="Changed * to /",
            risk_level="low",
            success=True,
            latency_ms=5,
            context={"task_id": "t1", "repo_path": "/tmp/r", "run_mode": "mock", "model_name": "mock"},
        )

        entries = logger.read_all()
        entry = entries[0]
        assert entry["event_type"] == "tool_call"
        assert entry["tool_name"] == "file_edited"
        assert entry["success"] is True
        assert entry["latency_ms"] == 5
        assert entry["task_id"] == "t1"


def test_get_stats_counts_events() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "trace.jsonl"
        logger = TraceLogger(log_path)
        logger.log_milestone("test_started", {"test_command": "pytest"})
        logger.log_milestone("test_finished", {"test_passed": True})

        stats = logger.get_stats()
        assert stats["total_events"] == 2
        assert stats["test_runs"] == 2
