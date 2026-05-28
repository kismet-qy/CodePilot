"""
MCP Security - enforces safety rules for MCP tool calls.
"""

from __future__ import annotations

from typing import Any


class MCPSecurity:
    """Enforces MCP security rules."""

    # MCP tools are read-only by default
    READ_ONLY_TOOLS = {
        "memory.search_cases",
        "memory.get_repo_summary",
        "skill.list",
        "skill.get",
        "trace.read",
        "benchmark.list_tasks",
    }

    # Tools that require explicit write permission
    WRITE_TOOLS: set[str] = set()

    @classmethod
    def is_read_only(cls, tool_name: str) -> bool:
        """Check if a tool is read-only."""
        return tool_name in cls.READ_ONLY_TOOLS

    @classmethod
    def is_write_allowed(cls, tool_name: str) -> bool:
        """Check if a write tool is explicitly allowed."""
        return tool_name in cls.WRITE_TOOLS

    @classmethod
    def validate_tool_call(cls, tool_name: str) -> dict[str, Any]:
        """Validate an MCP tool call. Returns permission result."""
        if cls.is_read_only(tool_name):
            return {"allowed": True, "reason": "Read-only MCP tool is always allowed"}

        if cls.is_write_allowed(tool_name):
            return {"allowed": True, "reason": "Write tool is explicitly allowed"}

        return {
            "allowed": False,
            "reason": f"Write operations require explicit allowlisting. Tool '{tool_name}' is not in the write allowlist.",
        }
