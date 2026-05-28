"""
TaskQueue - JSON-based persistent task queue.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional


class TaskQueue:
    """Local JSON-based task queue. No Redis/FastAPI dependency."""

    def __init__(self, queue_file: Path = None) -> None:
        self.queue_file = queue_file or Path("runs/task_queue.json")
        self.queue_file.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_file()

    def _ensure_file(self) -> None:
        if not self.queue_file.exists():
            self.queue_file.write_text(json.dumps({"tasks": []}), encoding="utf-8")

    def _read(self) -> dict[str, Any]:
        try:
            return json.loads(self.queue_file.read_text(encoding="utf-8"))
        except Exception:
            return {"tasks": []}

    def _write(self, data: dict[str, Any]) -> None:
        self.queue_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def submit_task(self, task_id: str, repo: str, task_prompt: str, test_command: str, mode: str = "react") -> dict[str, Any]:
        """Submit a new task to the queue."""
        data = self._read()
        entry = {
            "task_id": task_id,
            "repo": repo,
            "task_prompt": task_prompt,
            "test_command": test_command,
            "mode": mode,
            "status": "pending",
            "submitted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "started_at": None,
            "finished_at": None,
        }
        data["tasks"].append(entry)
        self._write(data)
        return entry

    def get_task(self, task_id: str) -> Optional[dict[str, Any]]:
        """Get a task by ID."""
        data = self._read()
        for t in data["tasks"]:
            if t["task_id"] == task_id:
                return t
        return None

    def update_status(self, task_id: str, status: str) -> None:
        """Update a task's status."""
        data = self._read()
        for t in data["tasks"]:
            if t["task_id"] == task_id:
                t["status"] = status
                if status == "running" and not t.get("started_at"):
                    t["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                if status in ("completed", "failed", "cancelled"):
                    t["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                break
        self._write(data)

    def list_tasks(self) -> list[dict[str, Any]]:
        """List all tasks in the queue."""
        data = self._read()
        return data.get("tasks", [])

    def cancel_task(self, task_id: str) -> bool:
        """Cancel a task."""
        data = self._read()
        for t in data["tasks"]:
            if t["task_id"] == task_id:
                t["status"] = "cancelled"
                t["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                self._write(data)
                return True
        return False

    def get_pending(self) -> list[dict[str, Any]]:
        """Get all pending tasks."""
        return [t for t in self.list_tasks() if t["status"] == "pending"]
