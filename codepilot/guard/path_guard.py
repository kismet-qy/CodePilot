"""
Path Guard - ensures file operations stay within repository boundaries.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


class PathGuard:
    """Validates that file paths are safe to access."""

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root.resolve()

    def check(self, target_path: str | Path, operation: str = "read") -> dict[str, Any]:
        """
        Check if a file path is safe to access.

        Args:
            target_path: The path being accessed
            operation: "read", "write", or "list"

        Returns:
            {"allowed": bool, "reason": str}
        """
        try:
            full_path = (self.workspace_root / target_path).resolve()
        except (ValueError, OSError):
            return {
                "allowed": False,
                "reason": f"Invalid path: {target_path}",
            }

        # Outside workspace check
        try:
            full_path.relative_to(self.workspace_root)
        except ValueError:
            # Allow reading system files like /dev/null
            if operation == "read" and str(full_path) in ["/dev/null", "NUL"]:
                return {"allowed": True, "reason": "Special file allowed"}
            return {
                "allowed": False,
                "reason": f"Path '{full_path}' is outside workspace '{self.workspace_root}'",
            }

        # Sensitive file check
        sensitive_patterns = [".env", ".ssh", ".aws", ".gcloud", "id_rsa", "credentials"]
        for pattern in sensitive_patterns:
            if pattern in full_path.parts or pattern in full_path.name:
                if operation != "read":
                    return {
                        "allowed": False,
                        "reason": f"Cannot {operation} sensitive file matching '{pattern}'",
                    }

        return {"allowed": True, "reason": f"Path is within workspace"}
