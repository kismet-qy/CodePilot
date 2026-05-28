"""
Memory Store - repo-level persistent memory for CodePilot.

Stores project metadata in .codepilot/memory.json:
  - tech_stack: detected technologies
  - test_command: how to run tests
  - important_files: key files in the project
  - past_tasks: IDs of previous tasks
  - past_fixes: successful fixes applied
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional


class MemoryStore:
    """Persistent repo-level memory for CodePilot tasks."""

    MEMORY_DIR = ".codepilot"
    MEMORY_FILE = "memory.json"

    def __init__(self, repo_path: Path) -> None:
        self.repo_path = Path(repo_path).resolve()
        self.memory_dir = self.repo_path / self.MEMORY_DIR
        self.memory_path = self.memory_dir / self.MEMORY_FILE

    def load(self) -> Optional[dict[str, Any]]:
        """Load memory from .codepilot/memory.json. Returns None if not found."""
        if not self.memory_path.exists():
            return None
        try:
            with open(self.memory_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

    def save(self, data: dict[str, Any]) -> None:
        """Save memory to .codepilot/memory.json."""
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        with open(self.memory_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)

    def update(self, updates: dict[str, Any]) -> dict[str, Any]:
        """Merge updates into existing memory."""
        current = self.load() or {}
        current.update(updates)
        self.save(current)
        return current

    def summarize(self) -> str:
        """Generate a human-readable summary of repo memory."""
        data = self.load()
        if not data:
            return ""

        lines = ["## Repository Memory\n"]

        if data.get("tech_stack"):
            lines.append(f"- **Tech Stack**: {', '.join(data['tech_stack'])}")

        if data.get("test_command"):
            lines.append(f"- **Test Command**: `{data['test_command']}`")

        if data.get("important_files"):
            lines.append(f"- **Important Files**: {', '.join(data['important_files'][:10])}")

        if data.get("past_tasks"):
            lines.append(f"- **Past Tasks**: {len(data['past_tasks'])} completed")

        if data.get("past_fixes"):
            lines.append(f"- **Past Fixes**: {len(data['past_fixes'])} successful")
            last_fix = data["past_fixes"][-1] if data["past_fixes"] else None
            if last_fix:
                lines.append(f"  - Last fix: {last_fix.get('task', 'Unknown')}")

        return "\n".join(lines)

    def record_task(
        self,
        task_id: str,
        task_prompt: str,
        test_command: str,
        success: bool,
        duration_ms: int,
    ) -> None:
        """Record a completed task in memory."""
        data = self.load() or {}

        # Update past_tasks
        past_tasks: list[str] = data.get("past_tasks", [])
        past_tasks.append(task_id)
        data["past_tasks"] = past_tasks[-50:]  # Keep last 50

        # Record fix if successful
        if success:
            past_fixes: list[dict[str, Any]] = data.get("past_fixes", [])
            past_fixes.append({
                "task_id": task_id,
                "task": task_prompt,
                "test": test_command,
                "duration_ms": duration_ms,
            })
            data["past_fixes"] = past_fixes[-50:]

        if "test_command" not in data:
            data["test_command"] = test_command

        self.save(data)
