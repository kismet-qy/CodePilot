"""
Base Agent class for all subagents. v0.2.1 — adds LLM support.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class SubagentAction:
    tool_name: str
    allowed: bool
    reason: str = ""


class BaseAgent(ABC):
    """Abstract base for all CodePilot subagents. Supports LLM-powered operation."""

    name: str = "base"
    role: str = "base"
    system_prompt: str = ""
    allowed_tools: list[str] = []
    forbidden_tools: list[str] = []

    def __init__(self, repo_path: Path, llm_client: Any = None, trace_logger: Any = None) -> None:
        self.repo_path = repo_path
        self.llm = llm_client
        self.trace = trace_logger
        self._actions: list[dict[str, Any]] = []
        self._mock_llm: bool = llm_client.mock_llm if llm_client else True

    @abstractmethod
    def run(self, context: dict[str, Any]) -> str:
        """Execute the agent's task. Returns output summary."""
        ...

    def run_llm(self, user_prompt: str, output_format: str = "json") -> dict[str, Any]:
        """Call LLM (or mock fallback) for agent reasoning. Returns parsed dict."""
        if self._mock_llm or not self.llm:
            return self._mock_response(user_prompt)

        if self.trace:
            self.trace.log_milestone("subagent_llm_request", {
                "agent": self.name, "mock": False, "prompt_len": len(user_prompt),
            })

        try:
            messages = [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": f"{user_prompt}\n\nOutput as JSON. Format: {output_format}"},
            ]
            response = self.llm.chat(messages)
            content = response.get("content", "")

            if self.trace:
                self.trace.log_milestone("subagent_llm_response", {
                    "agent": self.name, "content_len": len(content),
                })

            return self._parse_json_response(content)
        except Exception as e:
            if self.trace:
                self.trace.log_milestone("subagent_llm_error", {
                    "agent": self.name, "error": str(e)[:500],
                })
            return self._mock_response(user_prompt)

    def _mock_response(self, user_prompt: str) -> dict[str, Any]:
        """Override in subclasses for deterministic mock output."""
        return {"mock": True, "agent": self.name}

    def _parse_json_response(self, content: str) -> dict[str, Any]:
        """Extract JSON from LLM response text."""
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # Try to find JSON block
            if "```json" in content:
                block = content.split("```json")[1].split("```")[0]
                try:
                    return json.loads(block)
                except json.JSONDecodeError:
                    pass
            if "{" in content and "}" in content:
                start = content.index("{")
                end = content.rindex("}") + 1
                try:
                    return json.loads(content[start:end])
                except json.JSONDecodeError:
                    pass
            return {"raw_content": content, "parse_error": True}

    def build_prompt(self, context: dict[str, Any]) -> str:
        """Build a prompt string from context. Override in subclasses."""
        return "\n".join(f"{k}: {v}" for k, v in context.items())

    def validate_action(self, tool_name: str) -> SubagentAction:
        """Check if a tool is allowed for this agent."""
        if tool_name in self.forbidden_tools:
            return SubagentAction(tool_name=tool_name, allowed=False,
                reason=f"'{tool_name}' is forbidden for {self.name}")
        if tool_name in self.allowed_tools:
            return SubagentAction(tool_name=tool_name, allowed=True,
                reason=f"'{tool_name}' is allowed for {self.name}")
        return SubagentAction(tool_name=tool_name, allowed=False,
            reason=f"'{tool_name}' is not in {self.name}'s allowed list")

    def get_allowed_tools(self) -> list[str]:
        return [t for t in self.allowed_tools if t not in self.forbidden_tools]
