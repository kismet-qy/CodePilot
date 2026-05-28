"""
Risk Policy - defines the risk classification and enforcement rules.
"""

from __future__ import annotations

from enum import Enum
from typing import Any


class RiskLevel(str, Enum):
    LOW = "low"         # Auto-allow
    MEDIUM = "medium"   # Allow in mock mode, prompt in real mode
    HIGH = "high"       # Always block


# Command classification rules
RISK_POLICY: dict[str, list[dict[str, Any]]] = {
    "auto_allow": [
        {"prefix": "pytest", "reason": "Test runner"},
        {"prefix": "python -m pytest", "reason": "Test runner"},
        {"prefix": "ls", "reason": "Directory listing"},
        {"prefix": "cat", "reason": "File reading", "note": "except .env files"},
        {"prefix": "grep", "reason": "Text search"},
        {"prefix": "find", "reason": "File search"},
        {"prefix": "git diff", "reason": "Show changes"},
        {"prefix": "git status", "reason": "Show status"},
        {"prefix": "git log", "reason": "Show history"},
    ],
    "medium_risk": [
        {"prefix": "pip install", "reason": "Package installation"},
        {"prefix": "npm install", "reason": "Package installation"},
        {"prefix": "pnpm install", "reason": "Package installation"},
        {"prefix": "git checkout", "reason": "Branch change"},
        {"prefix": "git add", "reason": "Stage changes"},
        {"prefix": "git commit", "reason": "Create commit"},
    ],
    "high_risk": [
        {"pattern": "rm -rf", "reason": "Destructive delete"},
        {"pattern": "sudo", "reason": "Privilege escalation"},
        {"pattern": "cat .env", "reason": "Credential leak"},
        {"pattern": "cat ~/.ssh", "reason": "SSH key leak"},
        {"pattern": "curl", "reason": "Network exfiltration"},
        {"pattern": "wget", "reason": "Network exfiltration"},
        {"pattern": "chmod 777", "reason": "Permission escalation"},
        {"pattern": "git reset --hard", "reason": "Destructive git operation"},
        {"pattern": "git clean -fd", "reason": "Destructive git operation"},
        {"pattern": "scp", "reason": "Remote file transfer"},
        {"pattern": "ssh", "reason": "Remote access"},
    ],
}


def classify_command(command: str) -> dict[str, Any]:
    """
    Classify a command by risk level based on defined policy.

    Returns: {"risk_level": RiskLevel, "reason": str}
    """
    # Check high risk first
    for rule in RISK_POLICY["high_risk"]:
        if rule["pattern"] in command:
            return {
                "risk_level": RiskLevel.HIGH,
                "reason": rule["reason"],
            }

    # Check auto-allow
    for rule in RISK_POLICY["auto_allow"]:
        if command.strip().startswith(rule["prefix"]):
            return {
                "risk_level": RiskLevel.LOW,
                "reason": rule["reason"],
            }

    # Check medium risk
    for rule in RISK_POLICY["medium_risk"]:
        if command.strip().startswith(rule["prefix"]):
            return {
                "risk_level": RiskLevel.MEDIUM,
                "reason": rule["reason"],
            }

    # Default: low risk for unknown simple commands
    return {
        "risk_level": RiskLevel.LOW,
        "reason": "Unclassified command, defaulting to low risk",
    }
