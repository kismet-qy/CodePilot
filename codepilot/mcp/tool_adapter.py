"""
MCP Tool Adapter - adapts MCP tools to CodePilot's tool format.
"""

from __future__ import annotations

from typing import Any


class MCPToolAdapter:
    """Converts MCP tools to CodePilot-compatible tool schemas."""

    def to_code_pilot_tool(self, mcp_tool: dict[str, Any]) -> dict[str, Any]:
        """Convert an MCP tool definition to OpenAI tool call format."""
        return {
            "type": "function",
            "function": {
                "name": f"mcp__{mcp_tool['name'].replace('.', '__')}",
                "description": mcp_tool.get("description", ""),
                "parameters": mcp_tool.get("parameters", {"type": "object", "properties": {}}),
            },
        }

    def to_mcp_call(self, tool_name: str, arguments: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """Convert a CodePilot tool call back to MCP format."""
        # Remove mcp__ prefix and convert __ back to .
        mcp_name = tool_name.replace("mcp__", "").replace("__", ".")
        return mcp_name, arguments
