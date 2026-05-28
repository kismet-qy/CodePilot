"""
MCP Client - calls MCP tools through the adapter layer.
"""

from __future__ import annotations

from typing import Any

from .config import MCPConfig
from .tool_adapter import MCPToolAdapter
from .builtin_server import BuiltinMCPServer, get_builtin_tools
from ..trace.logger import TraceLogger


class MCPClient:
    """MCP host/client that calls MCP server tools."""

    def __init__(self, trace_logger: TraceLogger, config_path: Any = None) -> None:
        self.trace = trace_logger
        self.config = MCPConfig(config_path)
        self.adapter = MCPToolAdapter()
        self.builtin = BuiltinMCPServer()
        self._servers_loaded: list[str] = []
        self._tools_used: list[str] = []
        self._errors: int = 0

    def initialize(self) -> list[str]:
        """Load enabled MCP servers."""
        enabled = self.config.get_enabled_servers()
        self._servers_loaded = list(enabled.keys())
        for name in self._servers_loaded:
            self.trace.log_milestone("mcp_server_loaded", {
                "server_name": name,
                "config": enabled[name],
            })
        return self._servers_loaded

    def list_tools(self) -> list[dict[str, Any]]:
        """List all available MCP tools."""
        tools = get_builtin_tools()
        self.trace.log_milestone("mcp_tool_listed", {"tool_count": len(tools)})
        return tools

    def call_tool(self, tool_name: str, arguments: dict[str, Any] = None) -> dict[str, Any]:
        """Call an MCP tool."""
        arguments = arguments or {}
        ctx = {"tool_name": tool_name, "arguments": arguments}

        try:
            self.trace.log_milestone("mcp_tool_called", ctx)
            result = self.builtin.call_tool(tool_name, arguments)

            if "error" in result:
                self._errors += 1
                self.trace.log_milestone("mcp_error", {**ctx, "error": result["error"]})
            else:
                self._tools_used.append(tool_name)
                self.trace.log_milestone("mcp_tool_result", {
                    **ctx,
                    "success": True,
                    "result_size": len(str(result)),
                })

            return result
        except Exception as e:
            self._errors += 1
            self.trace.log_milestone("mcp_error", {**ctx, "error": str(e)})
            return {"error": str(e)}

    def get_summary(self) -> dict[str, Any]:
        return {
            "mcp_enabled": len(self._servers_loaded) > 0,
            "servers_loaded": self._servers_loaded,
            "mcp_tools_used": self._tools_used,
            "mcp_errors": self._errors,
        }
