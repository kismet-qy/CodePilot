"""
Cancellation - manages task cancellation signals.
"""

from __future__ import annotations


class CancellationManager:
    """Manages cancellation signals for running tasks."""

    def __init__(self) -> None:
        self._cancelled: set[str] = set()

    def mark_cancelled(self, task_id: str) -> None:
        """Mark a task as cancelled."""
        self._cancelled.add(task_id)

    def is_cancelled(self, task_id: str) -> bool:
        """Check if a task has been cancelled."""
        return task_id in self._cancelled

    def clear(self, task_id: str) -> None:
        """Clear cancellation for a task."""
        self._cancelled.discard(task_id)

    def get_cancelled(self) -> list[str]:
        """List all cancelled task IDs."""
        return sorted(self._cancelled)
