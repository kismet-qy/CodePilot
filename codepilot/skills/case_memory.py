"""
Skill Case Memory v0.2.1 — persists successful task cases per skill for improved matching.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class CaseMemory:
    """Manages per-skill case memory stored in .skills/<name>/cases.jsonl."""

    def __init__(self, skills_dir: Path = None) -> None:
        self.skills_dir = skills_dir or Path(".skills")

    def save_case(
        self,
        skill_name: str,
        task: str,
        repo_name: str,
        failure_summary: str,
        changed_files: list[str],
        patch_summary: str,
        test_command: str,
        success: bool,
    ) -> str:
        """Save a case to the skill's cases.jsonl. Returns case_id."""
        import uuid
        case_id = f"case_{uuid.uuid4().hex[:12]}"

        skill_dir = self.skills_dir / skill_name
        skill_dir.mkdir(parents=True, exist_ok=True)
        cases_file = skill_dir / "cases.jsonl"

        case = {
            "case_id": case_id,
            "task": task,
            "repo_name": repo_name,
            "failure_summary": failure_summary[:500],
            "changed_files": changed_files,
            "patch_summary": patch_summary[:500],
            "test_command": test_command,
            "success": success,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

        with open(cases_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(case, ensure_ascii=False) + "\n")

        return case_id

    def load_cases(self, skill_name: str) -> list[dict[str, Any]]:
        """Load all cases for a skill."""
        cases_file = self.skills_dir / skill_name / "cases.jsonl"
        if not cases_file.exists():
            return []

        cases: list[dict[str, Any]] = []
        with open(cases_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        cases.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        return cases

    def get_stats(self, skill_name: str) -> dict[str, Any]:
        """Get case memory stats for a skill."""
        cases = self.load_cases(skill_name)
        successes = sum(1 for c in cases if c.get("success"))
        return {
            "case_count": len(cases),
            "success_count": successes,
            "success_rate": successes / max(len(cases), 1),
            "last_case_at": cases[-1]["created_at"] if cases else None,
        }

    def compute_similarity(
        self,
        skill_name: str,
        task_prompt: str,
        failure_summary: str = "",
        changed_files: list[str] = None,
    ) -> list[dict[str, Any]]:
        """Compute text similarity between task and stored cases. Returns sorted matches."""
        cases = self.load_cases(skill_name)
        if not cases:
            return []

        task_tokens = set(task_prompt.lower().split())
        failure_tokens = set((failure_summary or "").lower().split())
        file_set = set(changed_files or [])

        scored: list[dict[str, Any]] = []
        for case in cases:
            case_tokens = set(case.get("task", "").lower().split())
            case_fail_tokens = set(case.get("failure_summary", "").lower().split())
            case_files = set(case.get("changed_files", []))

            # Task token overlap
            task_overlap = len(task_tokens & case_tokens) / max(len(task_tokens | case_tokens), 1)
            # Failure overlap
            fail_overlap = len(failure_tokens & case_fail_tokens) / max(len(failure_tokens | case_fail_tokens), 1) if failure_tokens else 0.0
            # File overlap
            file_overlap = len(file_set & case_files) / max(len(file_set | case_files), 1) if file_set else 0.0

            similarity = task_overlap * 0.5 + fail_overlap * 0.3 + file_overlap * 0.2
            scored.append({"case_id": case["case_id"], "similarity": round(similarity, 3), **case})

        return sorted(scored, key=lambda x: x["similarity"], reverse=True)
