"""
SkillStats - tracks per-skill success rates and usage.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class SkillStats:
    """Persistent skill statistics tracking."""

    def __init__(self, stats_file: Path = None) -> None:
        self.stats_file = stats_file or Path("runs") / "skill_stats.json"
        self._stats: dict[str, dict[str, Any]] = {}
        self.load()

    def load(self) -> None:
        if self.stats_file.exists():
            try:
                self._stats = json.loads(self.stats_file.read_text(encoding="utf-8"))
            except Exception:
                self._stats = {}

    def save(self) -> None:
        self.stats_file.parent.mkdir(parents=True, exist_ok=True)
        self.stats_file.write_text(json.dumps(self._stats, indent=2), encoding="utf-8")

    def record_usage(self, skill_name: str, success: bool, duration_ms: int = 0) -> None:
        if skill_name not in self._stats:
            self._stats[skill_name] = {"uses": 0, "successes": 0, "total_duration_ms": 0}
        self._stats[skill_name]["uses"] += 1
        if success:
            self._stats[skill_name]["successes"] += 1
        self._stats[skill_name]["total_duration_ms"] += duration_ms
        self.save()

    def get_success_rate(self, skill_name: str) -> float:
        entry = self._stats.get(skill_name, {})
        uses = entry.get("uses", 0)
        if uses == 0:
            return 0.0
        return entry.get("successes", 0) / uses

    def get_all_stats(self) -> dict[str, Any]:
        result = {}
        for name, data in self._stats.items():
            uses = data.get("uses", 0)
            result[name] = {
                **data,
                "success_rate": data.get("successes", 0) / max(uses, 1),
            }
        return result
