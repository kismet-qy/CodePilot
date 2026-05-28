"""Tests for Async Task Engine."""
import pytest
from pathlib import Path
import tempfile

from codepilot.async_engine.task_queue import TaskQueue
from codepilot.async_engine.checkpoint import CheckpointManager
from codepilot.async_engine.cancellation import CancellationManager
from codepilot.async_engine.scheduler import Scheduler
from codepilot.async_engine.worker import Worker
from codepilot.trace.logger import TraceLogger


class TestTaskQueue:
    def test_submit_task(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        entry = queue.submit_task("task_1", "./repo", "Fix bug", "pytest")
        assert entry["task_id"] == "task_1"
        assert entry["status"] == "pending"

    def test_get_task(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        queue.submit_task("task_1", "./repo", "Fix bug", "pytest")
        task = queue.get_task("task_1")
        assert task is not None
        assert task["task_id"] == "task_1"

    def test_get_task_not_found(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        assert queue.get_task("nonexistent") is None

    def test_update_status(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        queue.submit_task("task_1", "./repo", "Fix bug", "pytest")
        queue.update_status("task_1", "running")
        task = queue.get_task("task_1")
        assert task["status"] == "running"

    def test_list_tasks(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        queue.submit_task("task_1", "./repo", "Fix bug", "pytest")
        queue.submit_task("task_2", "./repo2", "Fix bug2", "pytest")
        tasks = queue.list_tasks()
        assert len(tasks) == 2

    def test_cancel_task(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        queue.submit_task("task_1", "./repo", "Fix bug", "pytest")
        assert queue.cancel_task("task_1")
        task = queue.get_task("task_1")
        assert task["status"] == "cancelled"

    def test_cancel_nonexistent(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        assert not queue.cancel_task("nonexistent")

    def test_get_pending(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        queue.submit_task("task_1", "./repo", "Fix bug", "pytest")
        assert len(queue.get_pending()) == 1
        queue.update_status("task_1", "running")
        assert len(queue.get_pending()) == 0

    def test_persistence(self):
        queue_file = Path(tempfile.mkdtemp()) / "queue.json"
        queue = TaskQueue(queue_file=queue_file)
        queue.submit_task("task_persist", "./repo", "Fix bug", "pytest")
        # New instance reads same file
        queue2 = TaskQueue(queue_file=queue_file)
        task = queue2.get_task("task_persist")
        assert task is not None
        assert task["task_id"] == "task_persist"


class TestCheckpointManager:
    def test_save_and_load(self):
        cm = CheckpointManager(runs_dir=Path(tempfile.mkdtemp()))
        cm.save_checkpoint("task_1", {
            "phase": "testing",
            "round": 3,
            "mode": "react",
            "current_plan": "Step 1",
            "changed_files": ["target.py"],
            "last_observation": "Fixed",
        })
        checkpoint = cm.load_checkpoint("task_1")
        assert checkpoint is not None
        assert checkpoint["phase"] == "testing"
        assert checkpoint["round"] == 3
        assert "target.py" in checkpoint["changed_files"]

    def test_load_not_found(self):
        cm = CheckpointManager(runs_dir=Path(tempfile.mkdtemp()))
        assert cm.load_checkpoint("nonexistent") is None

    def test_list_checkpoints(self):
        cm = CheckpointManager(runs_dir=Path(tempfile.mkdtemp()))
        cm.save_checkpoint("task_1", {"phase": "testing", "round": 1})
        cm.save_checkpoint("task_2", {"phase": "planning", "round": 0})
        checkpoints = cm.list_checkpoints()
        assert len(checkpoints) == 2
        assert "task_1" in checkpoints
        assert "task_2" in checkpoints


class TestCancellationManager:
    def test_mark_and_check(self):
        cm = CancellationManager()
        cm.mark_cancelled("task_1")
        assert cm.is_cancelled("task_1")
        assert not cm.is_cancelled("task_2")

    def test_clear(self):
        cm = CancellationManager()
        cm.mark_cancelled("task_1")
        cm.clear("task_1")
        assert not cm.is_cancelled("task_1")

    def test_get_cancelled(self):
        cm = CancellationManager()
        cm.mark_cancelled("task_1")
        cm.mark_cancelled("task_2")
        assert len(cm.get_cancelled()) == 2


class TestScheduler:
    def test_schedule_task(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        scheduler = Scheduler(queue)
        task_id = scheduler.schedule_task("./repo", "Fix bug", "pytest")
        assert task_id.startswith("task_")
        task = queue.get_task(task_id)
        assert task is not None
        assert task["status"] == "pending"

    def test_concurrency_check(self):
        queue = TaskQueue(queue_file=Path(tempfile.mkdtemp()) / "queue.json")
        scheduler = Scheduler(queue, max_concurrency=3)
        assert scheduler.can_run_more()
        scheduler.mark_running("task_1")
        scheduler.mark_running("task_2")
        scheduler.mark_running("task_3")
        assert not scheduler.can_run_more()
        scheduler.mark_done("task_1")
        assert scheduler.can_run_more()
