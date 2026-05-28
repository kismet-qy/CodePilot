"""
Security Scanner - simple static analysis for dangerous code patterns.
"""

from __future__ import annotations

import re
from typing import Any


class SecurityScanner:
    """Scans code diffs for dangerous patterns."""

    DANGEROUS_PATTERNS: list[tuple[str, str]] = [
        (r"\beval\s*\(", "eval() execution detected - potential code injection"),
        (r"\bexec\s*\(", "exec() execution detected - potential code injection"),
        (r"\bos\.system\s*\(", "os.system() shell execution detected"),
        (r"\bsubprocess\.Popen\s*\(", "subprocess.Popen() - review shell args"),
        (r"password\s*[=:]\s*['\"]", "Hardcoded password detected"),
        (r"api_key\s*[=:]\s*['\"]", "Hardcoded API key detected"),
        (r"secret\s*[=:]\s*['\"]", "Hardcoded secret detected"),
        (r"token\s*[=:]\s*['\"]", "Hardcoded token detected"),
        (r"\brm\s+-rf\b", "Dangerous rm -rf command in code"),
        (r"\bchmod\s+777\b", "chmod 777 detected in code"),
    ]

    def scan_diff(self, diff: str) -> list[str]:
        """Scan a git diff for dangerous patterns. Returns list of issues."""
        issues: list[str] = []
        added_lines = [l[1:] for l in diff.split("\n") if l.startswith("+") and not l.startswith("+++")]

        for line in added_lines:
            for pattern, message in self.DANGEROUS_PATTERNS:
                if re.search(pattern, line, re.IGNORECASE):
                    issues.append(f"{message}: '{line.strip()[:100]}'")
        return issues

    def scan_file(self, file_path: str, content: str) -> list[str]:
        """Scan file content for dangerous patterns."""
        issues: list[str] = []
        for pattern, message in self.DANGEROUS_PATTERNS:
            if re.search(pattern, content, re.IGNORECASE):
                issues.append(f"{file_path}: {message}")
        return issues

    def quick_scan(self, content: str) -> dict[str, Any]:
        """Quick security scan returning summary."""
        issues: list[str] = []
        for pattern, message in self.DANGEROUS_PATTERNS:
            if re.search(pattern, content, re.IGNORECASE):
                issues.append(message)

        risk_level = "high" if len(issues) >= 3 else ("medium" if issues else "low")
        return {
            "risk_level": risk_level,
            "issue_count": len(issues),
            "issues": issues,
        }
