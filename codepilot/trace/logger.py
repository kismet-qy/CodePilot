"""
Trace Logger - JSONL-based step-by-step execution logger v0.2.

Extended fields: mode, strategy, agent_name, skill_name, mcp_tool_name,
artifact_id, checkpoint_id, reviewer_round, context_tokens_estimate, compact_count.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


class TraceLogger:
    """Writes structured trace events to a JSONL file."""

    def __init__(self, file_path: Path) -> None:
        self.file_path = Path(file_path)
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self._step_count = 0

    def log_event(
        self,
        event_type: str,
        data: dict[str, Any],
        *,
        tool_name: Optional[str] = None,
        risk_level: str = "low",
        success: Optional[bool] = None,
        latency_ms: Optional[int] = None,
    ) -> None:
        """Log a generic trace event with all standard fields."""
        self._step_count += 1
        now = datetime.now(timezone.utc)
        entry: dict[str, Any] = {
            "step_index": self._step_count,
            "event_type": event_type,
            "tool_name": tool_name,
            "risk_level": risk_level,
            "created_at": now.isoformat(),
            "timestamp_unix": now.timestamp(),
        }
        if success is not None:
            entry["success"] = success
        if latency_ms is not None:
            entry["latency_ms"] = latency_ms
        entry.update(data)
        self._write_entry(entry)

    def log_tool_call(
        self,
        tool_name: str,
        input_summary: str,
        output_summary: str,
        risk_level: str = "low",
        success: bool = True,
        latency_ms: int = 0,
        context: Optional[dict[str, Any]] = None,
    ) -> None:
        """Log a tool call event."""
        self._step_count += 1
        entry: dict[str, Any] = {
            "step_index": self._step_count,
            "event_type": "tool_call",
            "tool_name": tool_name,
            "input_summary": input_summary[:500],
            "output_summary": output_summary[:500],
            "risk_level": risk_level,
            "success": success,
            "latency_ms": latency_ms,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "timestamp_unix": datetime.now(timezone.utc).timestamp(),
        }
        if context:
            entry.update(context)
        self._write_entry(entry)

    def log_milestone(
        self,
        name: str,
        data: dict[str, Any],
        *,
        tool_name: Optional[str] = None,
    ) -> None:
        """Log a named milestone event."""
        self.log_event(
            event_type=name,
            data=data,
            tool_name=tool_name,
            risk_level="low",
        )

    def log_error(
        self,
        error_type: str,
        data: dict[str, Any],
    ) -> None:
        """Log an error event."""
        self.log_event(
            event_type=error_type,
            data={"error_type": error_type, **data},
            success=False,
        )

    def _write_entry(self, entry: dict[str, Any]) -> None:
        """Append a JSON line to the trace file."""
        with open(self.file_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def read_all(self) -> list[dict[str, Any]]:
        """Read all trace entries from the file."""
        if not self.file_path.exists():
            return []
        entries: list[dict[str, Any]] = []
        with open(self.file_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return entries

    def get_stats(self) -> dict[str, Any]:
        """Get summary statistics from the trace."""
        entries = self.read_all()
        if not entries:
            return {"total_events": 0}

        tool_calls = [e for e in entries if e.get("event_type") == "tool_call"]
        errors = [e for e in entries if e.get("success") is False]
        milestones = [e for e in entries if e.get("event_type") not in ("tool_call",)]

        test_runs = [e for e in entries if e.get("event_type") in ("test_started", "test_finished")]

        return {
            "total_events": len(entries),
            "tool_calls": len(tool_calls),
            "errors": len(errors),
            "milestones": len(milestones),
            "test_runs": len(test_runs),
            "risk_levels": {
                "low": len([e for e in entries if e.get("risk_level") == "low"]),
                "medium": len([e for e in entries if e.get("risk_level") == "medium"]),
                "high": len([e for e in entries if e.get("risk_level") == "high"]),
            },
            "successful_tool_calls": len([e for e in tool_calls if e.get("success")]),
            "failed_tool_calls": len([e for e in tool_calls if not e.get("success")]),
        }
