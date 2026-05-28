"""Tests for Checkpoint Integration v0.2.1."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.async_engine.checkpoint import CheckpointManager
from codepilot.async_engine.task_queue import TaskQueue
from codepilot.async_engine.cancellation import CancellationManager


class TestCheckpointIntegration:
    def test_save_checkpoint_with_all_fields(self):
        cm = CheckpointManager(runs_dir=Path(tempfile.mkdtemp()))
        cm.save_checkpoint("task_cp1", {
            "phase": "testing",
            "round": 3,
            "mode": "react-skill",
            "strategy": "react_skill",
            "current_plan": "Fix timeout",
            "changed_files": ["config_loader.py"],
            "last_observation": "Test failed: timeout is None",
            "workspace_path": "/tmp/ws",
            "artifact_ids": ["art_1", "art_2"],
        })

        checkpoint = cm.load_checkpoint("task_cp1")
        assert checkpoint is not None
        assert checkpoint["phase"] == "testing"
        assert checkpoint["round"] == 3
        assert checkpoint["mode"] == "react-skill"
        assert "config_loader.py" in checkpoint["changed_files"]

    def test_checkpoint_after_edit(self):
        cm = CheckpointManager(runs_dir=Path(tempfile.mkdtemp()))
        cm.save_checkpoint("task_edit", {
            "phase": "executing",
            "round": 2,
            "changed_files": ["source.py", "test_source.py"],
            "last_observation": "File edited: source.py",
        })

        checkpoint = cm.load_checkpoint("task_edit")
        assert len(checkpoint.get("changed_files", [])) == 2

    def test_checkpoint_after_test(self):
        cm = CheckpointManager(runs_dir=Path(tempfile.mkdtemp()))
        cm.save_checkpoint("task_test", {
            "phase": "testing",
            "round": 4,
            "last_observation": "Test passed",
        })

        checkpoint = cm.load_checkpoint("task_test")
        assert checkpoint["phase"] == "testing"

    def test_status_shows_checkpoint(self):
        cm = CheckpointManager(runs_dir=Path(tempfile.mkdtemp()))
        checkpoint_path = cm.save_checkpoint("task_status", {
            "phase": "planning", "round": 1,
        })
        assert checkpoint_path.exists()

    def test_resume_loads_checkpoint(self):
        cm = CheckpointManager(runs_dir=Path(tempfile.mkdtemp()))
        cm.save_checkpoint("task_resume", {
            "phase": "executing", "round": 2,
            "changed_files": ["target.py"],
        })

        loaded = cm.load_checkpoint("task_resume")
        assert loaded is not None
        assert loaded["round"] == 2

    def test_list_checkpoints(self):
        cm = CheckpointManager(runs_dir=Path(tempfile.mkdtemp()))
        cm.save_checkpoint("t1", {"phase": "test", "round": 1})
        cm.save_checkpoint("t2", {"phase": "test", "round": 2})

        checkpoints = cm.list_checkpoints()
        assert len(checkpoints) == 2
        assert "t1" in checkpoints
        assert "t2" in checkpoints


class TestCancellationIntegration:
    def test_cancellation_check_in_loop(self):
        cancel = CancellationManager()
        assert not cancel.is_cancelled("task_1")
        cancel.mark_cancelled("task_1")
        assert cancel.is_cancelled("task_1")

    def test_cancellation_clear(self):
        cancel = CancellationManager()
        cancel.mark_cancelled("task_1")
        cancel.clear("task_1")
        assert not cancel.is_cancelled("task_1")


class TestTaskQueueIntegration:
    def test_queue_persistence(self):
        qfile = Path(tempfile.mkdtemp()) / "queue.json"
        queue = TaskQueue(queue_file=qfile)
        queue.submit_task("t1", "./repo", "Fix bug", "pytest", mode="react-skill")

        # Read back
        queue2 = TaskQueue(queue_file=qfile)
        task = queue2.get_task("t1")
        assert task is not None
        assert task["mode"] == "react-skill"
