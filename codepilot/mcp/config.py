"""
MCP Configuration - loads .mcp/codepilot_mcp.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class MCPConfig:
    """Loads and manages MCP server configuration."""

    DEFAULT_CONFIG = {
        "servers": {
            "codepilot-memory": {
                "command": "python",
                "args": ["-m", "codepilot.mcp.builtin_server"],
                "enabled": True,
            }
        }
    }

    def __init__(self, config_path: Path = None) -> None:
        self.config_path = config_path or Path(".mcp/codepilot_mcp.json")
        self._config: dict[str, Any] = {}

    def load(self) -> dict[str, Any]:
        """Load MCP configuration."""
        if self.config_path.exists():
            try:
                self._config = json.loads(self.config_path.read_text(encoding="utf-8"))
                return self._config
            except Exception:
                pass
        self._config = self.DEFAULT_CONFIG
        return self._config

    def get_servers(self) -> dict[str, Any]:
        """Get all server configurations."""
        cfg = self.load()
        return cfg.get("servers", {})

    def get_enabled_servers(self) -> dict[str, Any]:
        """Get only enabled servers."""
        return {
            name: cfg for name, cfg in self.get_servers().items()
            if cfg.get("enabled", True)
        }

    def is_server_enabled(self, name: str) -> bool:
        """Check if a specific server is enabled."""
        servers = self.get_servers()
        return servers.get(name, {}).get("enabled", False)
