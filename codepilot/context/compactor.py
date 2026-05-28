"""
Compactor - compacts context messages, tool outputs, test logs, and file content.
"""

from __future__ import annotations

from typing import Any


class Compactor:
    """Compacts various types of content to reduce context size."""

    @staticmethod
    def compact_messages(messages: list[dict[str, Any]], keep_system: bool = True) -> list[dict[str, Any]]:
        """Compact a list of messages, keeping system prompt and recent messages."""
        if len(messages) <= 6:
            return messages

        system_msgs = []
        if keep_system and messages and messages[0].get("role") == "system":
            system_msgs = [messages[0]]
            rest = messages[1:]
        else:
            rest = messages

        keep_last = 4
        middle_count = len(rest) - keep_last
        if middle_count > 0:
            summary = {
                "role": "user",
                "content": f"[Context compacted: {middle_count} messages summarized. Continuing from recent context.]",
            }
            return system_msgs + [summary] + rest[-keep_last:]

        return system_msgs + rest

    @staticmethod
    def compact_tool_outputs(outputs: list[str], max_outputs: int = 5) -> list[str]:
        """Keep only the most recent tool outputs."""
        if len(outputs) <= max_outputs:
            return outputs
        summary = f"[{len(outputs) - max_outputs} earlier tool outputs compacted]"
        return [summary] + outputs[-max_outputs:]

    @staticmethod
    def compact_test_logs(log: str, max_lines: int = 100) -> str:
        """Compact test logs, keeping most important lines."""
        lines = log.split("\n")
        if len(lines) <= max_lines:
            return log

        # Keep first 10 lines (header) and last 90 (results)
        head = "\n".join(lines[:10])
        tail = "\n".join(lines[-90:])
        return (
            f"{head}\n\n"
            f"... [{len(lines) - 100} lines compacted] ...\n\n"
            f"{tail}"
        )

    @staticmethod
    def compact_file_content(content: str, max_chars: int = 2000) -> str:
        """Truncate file content, keeping beginning and end."""
        if len(content) <= max_chars:
            return content
        head = content[:max_chars // 2]
        tail = content[-max_chars // 2:]
        return (
            f"{head}\n\n"
            f"... [{len(content) - max_chars} chars compacted] ...\n\n"
            f"{tail}"
        )
