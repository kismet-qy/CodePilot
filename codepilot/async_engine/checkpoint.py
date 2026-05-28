"""
Checkpoint - save and restore task execution state.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional


class CheckpointManager:
    """Manages task checkpoints for pause/resume support."""

    def __init__(self, runs_dir: Path = None) -> None:
        self.runs_dir = runs_dir or Path("runs")

    def save_checkpoint(self, task_id: str, state: dict[str, Any]) -> Path:
        """Save a checkpoint for a task."""
        checkpoint_dir = self.runs_dir / task_id
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        checkpoint_file = checkpoint_dir / "checkpoint.json"

        checkpoint = {
            "task_id": task_id,
            "phase": state.get("phase", ""),
            "round": state.get("round", 0),
            "mode": state.get("mode", ""),
            "current_plan": state.get("current_plan", ""),
            "changed_files": state.get("changed_files", []),
            "last_observation": state.get("last_observation", ""),
            "context_snapshot": state.get("context_snapshot", ""),
            "workspace_path": state.get("workspace_path", ""),
        }
        checkpoint_file.write_text(json.dumps(checkpoint, indent=2, ensure_ascii=False), encoding="utf-8")
        return checkpoint_file

    def load_checkpoint(self, task_id: str) -> Optional[dict[str, Any]]:
        """Load a task's checkpoint."""
        checkpoint_file = self.runs_dir / task_id / "checkpoint.json"
        if not checkpoint_file.exists():
            return None
        try:
            return json.loads(checkpoint_file.read_text(encoding="utf-8"))
        except Exception:
            return None

    def list_checkpoints(self) -> list[str]:
        """List all tasks that have checkpoints."""
        if not self.runs_dir.exists():
            return []
        return [
            d.name for d in self.runs_dir.iterdir()
            if d.is_dir() and (d / "checkpoint.json").exists()
        ]
