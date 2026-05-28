"""
Built-in MCP server - codepilot-memory.

Exposes tools:
  - memory.search_cases
  - memory.get_repo_summary
  - skill.list
  - skill.get
  - trace.read
  - benchmark.list_tasks
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..memory.memory_store import MemoryStore
from ..skills.registry import SkillRegistry


BUILTIN_TOOLS: list[dict[str, Any]] = [
    {
        "name": "memory.search_cases",
        "description": "Search historical fix cases by query and repo",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "repo": {"type": "string", "description": "Repository path"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory.get_repo_summary",
        "description": "Get repository memory summary",
        "parameters": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "Repository path"},
            },
            "required": ["repo"],
        },
    },
    {
        "name": "skill.list",
        "description": "List all registered skills",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "skill.get",
        "description": "Get skill details by name",
        "parameters": {
            "type": "object",
            "properties": {
                "skill_name": {"type": "string", "description": "Skill name"},
            },
            "required": ["skill_name"],
        },
    },
    {
        "name": "trace.read",
        "description": "Read trace summary for a task",
        "parameters": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task ID"},
            },
            "required": ["task_id"],
        },
    },
    {
        "name": "benchmark.list_tasks",
        "description": "List all benchmark tasks",
        "parameters": {"type": "object", "properties": {}},
    },
]


def get_builtin_tools() -> list[dict[str, Any]]:
    """Return the list of built-in MCP tools."""
    return BUILTIN_TOOLS


class BuiltinMCPServer:
    """Lightweight built-in MCP server for codepilot-memory."""

    def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Execute a built-in MCP tool call."""
        if tool_name == "memory.search_cases":
            return self._search_cases(arguments)
        elif tool_name == "memory.get_repo_summary":
            return self._get_repo_summary(arguments)
        elif tool_name == "skill.list":
            return self._skill_list(arguments)
        elif tool_name == "skill.get":
            return self._skill_get(arguments)
        elif tool_name == "trace.read":
            return self._trace_read(arguments)
        elif tool_name == "benchmark.list_tasks":
            return self._benchmark_list(arguments)
        else:
            return {"error": f"Unknown tool: {tool_name}"}

    def _search_cases(self, args: dict[str, Any]) -> dict[str, Any]:
        query = args.get("query", "")
        repo = args.get("repo", "")
        store = MemoryStore(Path(repo) if repo else Path.cwd())
        memory = store.load()
        if not memory:
            return {"results": [], "total": 0}
        past_fixes = memory.get("past_fixes", [])
        matching = [
            f for f in past_fixes
            if query.lower() in f.get("task", "").lower()
        ]
        return {"results": matching[:10], "total": len(matching)}

    def _get_repo_summary(self, args: dict[str, Any]) -> dict[str, Any]:
        repo = args.get("repo", ".")
        store = MemoryStore(Path(repo))
        summary = store.summarize()
        return {"summary": summary}

    def _skill_list(self, args: dict[str, Any]) -> dict[str, Any]:
        registry = SkillRegistry()
        skills = registry.list_skills()
        return {"skills": skills, "total": len(skills)}

    def _skill_get(self, args: dict[str, Any]) -> dict[str, Any]:
        skill_name = args.get("skill_name", "")
        registry = SkillRegistry()
        skill = registry.get_skill(skill_name)
        if not skill:
            return {"error": f"Skill not found: {skill_name}"}
        return {
            "name": skill.name,
            "description": skill.description,
            "triggers": skill.triggers,
            "tools": skill.tools,
            "workflow": skill.workflow,
            "constraints": skill.constraints,
        }

    def _trace_read(self, args: dict[str, Any]) -> dict[str, Any]:
        task_id = args.get("task_id", "")
        trace_file = Path("runs") / task_id / "trace.jsonl"
        if not trace_file.exists():
            return {"error": f"Trace not found for task: {task_id}", "events": []}
        try:
            from ..trace.logger import TraceLogger
            logger = TraceLogger(trace_file)
            stats = logger.get_stats()
            return {"task_id": task_id, "stats": stats}
        except Exception as e:
            return {"error": str(e)}

    def _benchmark_list(self, args: dict[str, Any]) -> dict[str, Any]:
        bench_file = Path("benchmarks/tasks.json")
        if not bench_file.exists():
            return {"tasks": [], "total": 0}
        try:
            tasks = json.loads(bench_file.read_text(encoding="utf-8"))
            return {"tasks": tasks, "total": len(tasks)}
        except Exception as e:
            return {"error": str(e)}
