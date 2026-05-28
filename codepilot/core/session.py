"""
Session persistence - save and load agent sessions.

Adapted from CoreCoder under the MIT License.
Refactored for CodePilot's task-based runtime.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional


SESSION_DIR = Path.home() / ".codepilot" / "sessions"


def save_session(session_id: str, messages: list[dict[str, Any]]) -> Path:
    """Save a conversation session to disk."""
    session_dir = SESSION_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    session_file = session_dir / "session.json"
    with open(session_file, "w", encoding="utf-8") as f:
        json.dump({
            "session_id": session_id,
            "messages": messages,
        }, f, indent=2, ensure_ascii=False)

    return session_file


def load_session(session_id: str) -> Optional[list[dict[str, Any]]]:
    """Load a saved conversation session. Returns None if not found."""
    session_file = SESSION_DIR / session_id / "session.json"
    if not session_file.exists():
        return None

    try:
        with open(session_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("messages", [])
    except (json.JSONDecodeError, OSError):
        return None


def list_sessions() -> list[str]:
    """List all saved session IDs."""
    if not SESSION_DIR.exists():
        return []
    return [
        d.name for d in SESSION_DIR.iterdir()
        if d.is_dir() and (d / "session.json").exists()
    ]
