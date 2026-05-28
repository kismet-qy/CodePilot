"""
MCP Server Registry - manages allowed MCP servers.
"""

from __future__ import annotations

from typing import Any


class MCPServerRegistry:
    """Registry of MCP servers with allowlist enforcement."""

    def __init__(self) -> None:
        self._servers: dict[str, dict[str, Any]] = {}
        self._allowlist: set[str] = {"codepilot-memory"}

    def register(self, name: str, config: dict[str, Any]) -> None:
        """Register an MCP server."""
        self._servers[name] = config

    def is_allowed(self, name: str) -> bool:
        """Check if a server is in the allowlist."""
        return name in self._allowlist

    def list_servers(self) -> list[str]:
        """List registered servers."""
        return list(self._servers.keys())

    def get_server(self, name: str) -> dict[str, Any] | None:
        """Get a server config by name."""
        if not self.is_allowed(name):
            return None
        return self._servers.get(name)
