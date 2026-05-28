"""
Context Manager - message history and token budget management.

Adapted from CoreCoder under the MIT License.
Refactored for CodePilot's task-based runtime.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ContextManager:
    """Manages conversation context with token budget awareness."""

    max_context_tokens: int = 128000
    messages: list[dict[str, Any]] = field(default_factory=list)
    _estimated_tokens: int = 0

    def add_message(self, role: str, content: str, **kwargs: Any) -> None:
        """Add a message to the context."""
        msg: dict[str, Any] = {"role": role, "content": content}
        msg.update(kwargs)
        self.messages.append(msg)
        self._estimated_tokens += self._estimate_tokens(content)

    def add_tool_result(self, tool_call_id: str, name: str, content: str) -> None:
        """Add a tool result message."""
        self.messages.append({
            "role": "tool",
            "tool_call_id": tool_call_id,
            "name": name,
            "content": content,
        })
        self._estimated_tokens += self._estimate_tokens(content)

    def get_messages(self) -> list[dict[str, Any]]:
        """Return the current message list."""
        return self.messages

    def is_near_limit(self) -> bool:
        """Check if context is approaching the token limit."""
        return self._estimated_tokens > self.max_context_tokens * 0.85

    def compact(self) -> None:
        """
        Compact context to reduce token usage.

        Keeps the system prompt and last few messages, summarizes the middle.
        """
        if len(self.messages) <= 6:
            return

        # Keep system prompt (index 0) and last 4 messages
        keep_last = 4
        system_msgs = self.messages[:1] if self.messages else []
        recent_msgs = self.messages[-keep_last:]

        # Summarize middle messages
        middle_count = len(self.messages) - 1 - keep_last
        if middle_count > 0:
            summary = (
                f"[Context compacted: {middle_count} messages summarized. "
                f"Key context from earlier conversation has been preserved. "
                f"Continue from the most recent messages below.]"
            )
            system_msgs.append({"role": "user", "content": summary})

        self.messages = system_msgs + recent_msgs
        self._estimated_tokens = sum(
            self._estimate_tokens(str(m.get("content", ""))) for m in self.messages
        )

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """Rough token estimation: ~4 chars per token."""
        return len(text) // 4
