"""
ActionParser - parses LLM responses into ActionRequests for the ReAct loop.
"""

from __future__ import annotations

from typing import Any

from .schemas import ActionRequest


class ActionParser:
    """Parses LLM tool calls into structured ActionRequests with risk assessment."""

    HIGH_RISK_PATTERNS = ["rm", "sudo", "chmod", "git reset --hard", "git push", "curl", "wget"]
    MEDIUM_RISK_PATTERNS = ["pip install", "npm install", "git commit", "git add"]

    @staticmethod
    def parse_tool_call(tool_call: dict[str, Any]) -> ActionRequest:
        """Parse a single tool call into an ActionRequest."""
        func = tool_call.get("function", {})
        tool_name = func.get("name", "unknown")
        try:
            import json
            args_str = func.get("arguments", "{}")
            args = json.loads(args_str) if isinstance(args_str, str) else args_str
        except (json.JSONDecodeError, TypeError):
            args = {}

        risk_level = ActionParser._assess_risk(tool_name, args)
        requires_permission = risk_level in ("medium", "high")

        return ActionRequest(
            tool_name=tool_name,
            args=args,
            risk_level=risk_level,
            requires_permission=requires_permission,
        )

    @staticmethod
    def parse_mock_response(content: str) -> ActionRequest:
        """Parse a mock response into a synthetic ActionRequest for MOCK_LLM mode."""
        return ActionRequest(
            tool_name="mock_action",
            args={"content": content[:500]},
            risk_level="low",
            requires_permission=False,
        )

    @staticmethod
    def _assess_risk(tool_name: str, args: dict[str, Any]) -> str:
        """Assess the risk level of a tool call."""
        command = args.get("command", "")
        for pattern in ActionParser.HIGH_RISK_PATTERNS:
            if pattern in command:
                return "high"
        for pattern in ActionParser.MEDIUM_RISK_PATTERNS:
            if pattern in command:
                return "medium"
        if tool_name in ("bash", "write_file", "edit_file"):
            return "medium"
        return "low"
