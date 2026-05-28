"""Tests for MCP Integration."""
import pytest
import json
from pathlib import Path
import tempfile

from codepilot.mcp.config import MCPConfig
from codepilot.mcp.builtin_server import BuiltinMCPServer, get_builtin_tools
from codepilot.mcp.tool_adapter import MCPToolAdapter
from codepilot.mcp.server_registry import MCPServerRegistry
from codepilot.mcp.security import MCPSecurity
from codepilot.mcp.client import MCPClient
from codepilot.trace.logger import TraceLogger


class TestMCPConfig:
    def test_default_config(self):
        config = MCPConfig(config_path=Path(tempfile.mkdtemp()) / "nonexistent.json")
        cfg = config.load()
        assert "servers" in cfg
        assert "codepilot-memory" in cfg["servers"]

    def test_get_enabled_servers(self):
        config = MCPConfig(config_path=Path(tempfile.mkdtemp()) / "nonexistent.json")
        enabled = config.get_enabled_servers()
        assert "codepilot-memory" in enabled
        assert enabled["codepilot-memory"]["enabled"] is True


class TestBuiltinServer:
    def test_get_builtin_tools(self):
        tools = get_builtin_tools()
        assert len(tools) == 6
        tool_names = {t["name"] for t in tools}
        assert "skill.list" in tool_names
        assert "memory.search_cases" in tool_names
        assert "trace.read" in tool_names
        assert "benchmark.list_tasks" in tool_names

    def test_skill_list(self):
        server = BuiltinMCPServer()
        result = server.call_tool("skill.list", {})
        assert "skills" in result
        assert result["total"] >= 6

    def test_skill_get(self):
        server = BuiltinMCPServer()
        result = server.call_tool("skill.get", {"skill_name": "python_pytest_debug"})
        assert "name" in result
        assert result["name"] == "python_pytest_debug"

    def test_skill_get_not_found(self):
        server = BuiltinMCPServer()
        result = server.call_tool("skill.get", {"skill_name": "nonexistent"})
        assert "error" in result

    def test_memory_get_repo_summary(self):
        server = BuiltinMCPServer()
        result = server.call_tool("memory.get_repo_summary", {"repo": "."})
        assert "summary" in result

    def test_memory_search_cases(self):
        server = BuiltinMCPServer()
        result = server.call_tool("memory.search_cases", {"query": "bug"})
        assert "results" in result
        assert "total" in result

    def test_benchmark_list(self):
        server = BuiltinMCPServer()
        result = server.call_tool("benchmark.list_tasks", {})
        assert "tasks" in result or "error" in result

    def test_trace_read_not_found(self):
        server = BuiltinMCPServer()
        result = server.call_tool("trace.read", {"task_id": "nonexistent"})
        assert "error" in result

    def test_unknown_tool(self):
        server = BuiltinMCPServer()
        result = server.call_tool("unknown.tool", {})
        assert "error" in result


class TestMCPToolAdapter:
    def test_to_code_pilot_tool(self):
        adapter = MCPToolAdapter()
        mcp_tool = {
            "name": "skill.list",
            "description": "List all skills",
            "parameters": {"type": "object", "properties": {}},
        }
        result = adapter.to_code_pilot_tool(mcp_tool)
        assert result["type"] == "function"
        assert result["function"]["name"] == "mcp__skill__list"

    def test_to_mcp_call(self):
        adapter = MCPToolAdapter()
        name, args = adapter.to_mcp_call("mcp__skill__list", {})
        assert name == "skill.list"


class TestMCPServerRegistry:
    def test_allowlist(self):
        reg = MCPServerRegistry()
        assert reg.is_allowed("codepilot-memory")
        assert not reg.is_allowed("unknown-server")

    def test_register(self):
        reg = MCPServerRegistry()
        reg.register("test-server", {"command": "python"})
        assert "test-server" in reg.list_servers()


class TestMCPSecurity:
    def test_read_only_tools(self):
        for tool in ["skill.list", "memory.search_cases", "benchmark.list_tasks"]:
            assert MCPSecurity.is_read_only(tool)

    def test_validate_allowed(self):
        result = MCPSecurity.validate_tool_call("skill.list")
        assert result["allowed"] is True

    def test_validate_write_not_allowed(self):
        result = MCPSecurity.validate_tool_call("unknown.write.tool")
        assert result["allowed"] is False


class TestMCPClient:
    def test_initialize(self):
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
            trace = TraceLogger(Path(f.name))
        client = MCPClient(trace)
        servers = client.initialize()
        assert "codepilot-memory" in servers

    def test_list_tools(self):
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
            trace = TraceLogger(Path(f.name))
        client = MCPClient(trace)
        tools = client.list_tools()
        assert len(tools) >= 6

    def test_call_tool(self):
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
            trace = TraceLogger(Path(f.name))
        client = MCPClient(trace)
        result = client.call_tool("skill.list", {})
        assert "skills" in result

    def test_call_tool_error(self):
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
            trace = TraceLogger(Path(f.name))
        client = MCPClient(trace)
        result = client.call_tool("nonexistent.tool", {})
        assert "error" in result

    def test_get_summary(self):
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
            trace = TraceLogger(Path(f.name))
        client = MCPClient(trace)
        client.initialize()
        summary = client.get_summary()
        assert "mcp_enabled" in summary
        assert "servers_loaded" in summary
