"""
MCP Integration for CodePilot v0.2.
"""

from .client import MCPClient
from .config import MCPConfig
from .tool_adapter import MCPToolAdapter
from .server_registry import MCPServerRegistry
from .builtin_server import get_builtin_tools

__all__ = [
    "MCPClient",
    "MCPConfig",
    "MCPToolAdapter",
    "MCPServerRegistry",
    "get_builtin_tools",
]
