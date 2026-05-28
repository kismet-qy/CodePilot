"""
Scheduler - schedules tasks and eval runs with concurrency control.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .task_queue import TaskQueue


class Scheduler:
    """Schedules task execution with concurrency management."""

    def __init__(self, task_queue: TaskQueue, max_concurrency: int = 3) -> None:
        self.queue = task_queue
        self.max_concurrency = max_concurrency
        self._running: set[str] = set()

    def schedule_task(
        self, repo: str, task_prompt: str, test_command: str, mode: str = "react",
    ) -> str:
        """Schedule a single task. Returns task_id."""
        import uuid
        task_id = f"task_{uuid.uuid4().hex[:12]}"
        self.queue.submit_task(
            task_id=task_id,
            repo=repo,
            task_prompt=task_prompt,
            test_command=test_command,
            mode=mode,
        )
        return task_id

    def schedule_eval(self, benchmark_file: Path, strategies: list[str]) -> dict[str, Any]:
        """Schedule a multi-strategy eval run."""
        return {
            "benchmark": str(benchmark_file),
            "strategies": strategies,
            "status": "scheduled",
        }

    def can_run_more(self) -> bool:
        """Check if more tasks can be started."""
        return len(self._running) < self.max_concurrency

    def mark_running(self, task_id: str) -> None:
        self._running.add(task_id)

    def mark_done(self, task_id: str) -> None:
        self._running.discard(task_id)
