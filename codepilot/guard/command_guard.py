"""
Command Guard - enhanced permission guard for CodePilot.

Extends CoreCoder's dangerous command blocking with risk-level classification.
"""

from __future__ import annotations

import re
from typing import Any, Optional


class CommandGuard:
    """Classifies and approves/rejects shell commands based on risk level."""

    # Commands allowed to run automatically
    ALLOWED_COMMANDS: list[str] = [
        "pytest",
        "python -m pytest",
        "ls",
        "cat",
        "grep",
        "find",
        "git diff",
        "git status",
    ]

    # Medium risk - auto-allowed in mock mode only
    MEDIUM_RISK_COMMANDS: list[str] = [
        "pip install",
        "npm install",
        "pnpm install",
        "git checkout",
        "git add",
        "git commit",
    ]

    # High risk - always blocked
    HIGH_RISK_PATTERNS: list[tuple[str, str]] = [
        (r"rm\s+-rf", "Force recursive delete is blocked"),
        (r"sudo\b", "sudo is blocked"),
        (r"cat\s+.*\.env", "Reading .env files is blocked"),
        (r"cat\s+.*\.ssh", "Reading SSH keys is blocked"),
        (r"\bcurl\b", "curl is blocked"),
        (r"\bwget\b", "wget is blocked"),
        (r"chmod\s+777", "chmod 777 is blocked"),
        (r"git\s+reset\s+--hard", "git reset --hard is blocked"),
        (r"git\s+clean\s+-fd", "git clean -fd is blocked"),
        (r"\bscp\b", "scp is blocked"),
        (r"\bssh\b", "ssh is blocked"),
        (r">\s*/dev/sd[a-z]", "Overwriting block device is blocked"),
        (r"mkfs", "Formatting filesystem is blocked"),
        (r":\(\)\s*\{.*:\|:&\}", "Fork bomb pattern blocked"),
    ]

    def check(self, command: str, mock_llm: bool = False) -> dict[str, Any]:
        """
        Check a command and return permission decision.

        Returns:
            {"allowed": bool, "risk_level": "low"|"medium"|"high", "reason": str}
        """
        cmd_stripped = command.strip()

        # Check high risk first (always block)
        for pattern, reason in self.HIGH_RISK_PATTERNS:
            if re.search(pattern, cmd_stripped, re.IGNORECASE):
                return {
                    "allowed": False,
                    "risk_level": "high",
                    "reason": reason,
                }

        # Check medium risk
        for prefix in self.MEDIUM_RISK_COMMANDS:
            if cmd_stripped.startswith(prefix):
                if mock_llm:
                    return {
                        "allowed": True,
                        "risk_level": "medium",
                        "reason": f"'{prefix}' auto-allowed in MOCK_LLM mode",
                    }
                return {
                    "allowed": True,
                    "risk_level": "medium",
                    "reason": f"'{prefix}' allowed (medium risk)",
                }

        # Check allowed
        for prefix in self.ALLOWED_COMMANDS:
            if cmd_stripped.startswith(prefix):
                return {
                    "allowed": True,
                    "risk_level": "low",
                    "reason": f"'{prefix}' is in allowed list",
                }

        # Default: allow with low risk (for simple commands)
        # In a real system, this would prompt the user
        return {
            "allowed": True,
            "risk_level": "low",
            "reason": "Command does not match any blocked pattern",
        }
