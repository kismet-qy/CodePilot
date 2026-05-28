"""
CoderAgent v0.2.1 — LLM-powered code patching with structured output.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import BaseAgent


class CoderAgent(BaseAgent):
    """LLM-powered coder. Proposes structured patches via edit_file instructions."""

    name = "CoderAgent"
    role = "coder"
    system_prompt = (
        "You are a precise coder. Follow the plan exactly. "
        "Make minimal, targeted changes. Output as JSON with: "
        "patch_intent, target_file, old_string, new_string, requires_test. "
        "old_string and new_string must be exact code lines to replace."
    )
    allowed_tools = ["read_file", "edit_file", "write_file", "grep"]
    forbidden_tools = ["bash"]

    OUTPUT_SCHEMA = {
        "patch_intent": "Fix bug in function X",
        "target_file": "source.py",
        "old_string": "return a * b",
        "new_string": "return a / b",
        "requires_test": True,
    }

    def run(self, context: dict[str, Any]) -> str:
        task = context.get("task_prompt", "")
        plan = context.get("plan", "")
        exploration = context.get("exploration", "")
        repo = str(context.get("repo_path", self.repo_path))

        prompt = (
            f"Task: {task}\n"
            f"Plan: {plan[:2000]}\n"
            f"Exploration Results: {exploration[:2000]}\n\n"
            f"Propose a code patch. Output as JSON with these fields:\n"
            f"{json.dumps(self.OUTPUT_SCHEMA, indent=2)}"
        )

        result = self.run_llm(prompt, "json")
        self._actions.append({"type": "patch_proposed", "output": result})

        if self.trace:
            self.trace.log_milestone("subagent_patch_proposed", {
                "agent": self.name,
                "target_file": result.get("target_file", ""),
                "patch_intent": str(result.get("patch_intent", ""))[:200],
            })

        # Write structured output
        run_dir = context.get("run_dir")
        if run_dir:
            out_dir = Path(run_dir) / "subagents"
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "coder_output.json").write_text(
                json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

        # Apply the patch if old_string is provided
        target_file = result.get("target_file", "")
        old_str = result.get("old_string", "")
        new_str = result.get("new_string", "")

        if target_file and old_str:
            full_path = (Path(repo) / target_file).resolve()
            try:
                full_path.relative_to(Path(repo).resolve())
                content = full_path.read_text(encoding="utf-8")
                if old_str in content:
                    new_content = content.replace(old_str, new_str, 1)
                    full_path.write_text(new_content, encoding="utf-8")
                    return f"## Coder Summary\nPatch applied: {target_file} — {result.get('patch_intent', 'fix')}"
                return f"## Coder Summary\nold_string not found in {target_file}. Patch NOT applied."
            except (ValueError, FileNotFoundError) as e:
                return f"## Coder Summary\nError: {e}"
        return f"## Coder Summary\nPlan reviewed. Patch intent: {result.get('patch_intent', 'none')}"

    def _mock_response(self, user_prompt: str) -> dict[str, Any]:
        return {
            "patch_intent": "Apply deterministic mock fix based on task pattern.",
            "target_file": "target.py",
            "old_string": "",
            "new_string": "",
            "requires_test": True,
        }
