"""
Worker - runs tasks asynchronously from the task queue.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from .task_queue import TaskQueue
from .checkpoint import CheckpointManager
from .cancellation import CancellationManager
from ..trace.logger import TraceLogger
from ..core.models import TaskConfig
from ..core.task_runner import TaskRunner


class Worker:
    """Processes queued tasks asynchronously."""

    def __init__(
        self,
        task_queue: TaskQueue,
        trace_logger: TraceLogger,
        max_concurrency: int = 3,
    ) -> None:
        self.queue = task_queue
        self.trace = trace_logger
        self.max_concurrency = max_concurrency
        self.cancellation = CancellationManager()
        self.checkpoint_manager = CheckpointManager()

    async def run_worker(self) -> None:
        """Main worker loop - processes pending tasks."""
        pending = self.queue.get_pending()
        if not pending:
            return

        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def process(task_entry: dict[str, Any]) -> None:
            async with semaphore:
                await self.run_task_async(task_entry)

        tasks = [process(t) for t in pending]
        await asyncio.gather(*tasks)

    async def run_task_async(self, task_entry: dict[str, Any]) -> dict[str, Any]:
        """Run a single task asynchronously."""
        task_id = task_entry["task_id"]
        self.queue.update_status(task_id, "running")
        self.trace.log_milestone("task_started_async", {"task_id": task_id})

        try:
            config = TaskConfig(
                repo_path=Path(task_entry["repo"]),
                task_prompt=task_entry["task_prompt"],
                test_command=task_entry["test_command"],
                task_id=task_id,
                mode=task_entry.get("mode", "react"),
            )

            # Check cancellation
            if self.cancellation.is_cancelled(task_id):
                self.queue.update_status(task_id, "cancelled")
                self.trace.log_milestone("task_cancelled", {"task_id": task_id})
                return {"task_id": task_id, "status": "cancelled"}

            runner = TaskRunner(config)
            result = runner.run()

            status = "completed" if result.test_passed else "failed"
            self.queue.update_status(task_id, status)

            return {"task_id": task_id, "status": status, "test_passed": result.test_passed}

        except Exception as e:
            self.queue.update_status(task_id, "failed")
            self.trace.log_milestone("task_failed", {"task_id": task_id, "error": str(e)})
            return {"task_id": task_id, "status": "failed", "error": str(e)}

    async def run_eval_async(self, benchmark_file: Path, concurrency: int = 3) -> dict[str, Any]:
        """Run benchmark evaluation asynchronously with concurrency."""
        import json

        tasks_data = json.loads(benchmark_file.read_text(encoding="utf-8"))
        semaphore = asyncio.Semaphore(concurrency)

        async def run_one(task_def: dict[str, Any]) -> dict[str, Any]:
            async with semaphore:
                # Simulated run - in real mode would execute task
                await asyncio.sleep(0.01)
                return {"task_id": task_def["id"], "completed": True}

        all_tasks = [run_one(t) for t in tasks_data]
        results = await asyncio.gather(*all_tasks)

        return {"total": len(results), "completed": sum(1 for r in results if r.get("completed"))}
