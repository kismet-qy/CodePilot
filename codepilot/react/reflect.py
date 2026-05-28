"""
Reflector - generates reflections based on action outcomes in the ReAct loop.
"""

from __future__ import annotations

from typing import Any

from .schemas import Reflection, ReActStep


class Reflector:
    """Generates reflections on action outcomes to guide the next step."""

    def reflect(
        self,
        step: ReActStep,
        test_results: list[dict[str, Any]],
        changed_files: list[str],
    ) -> Reflection:
        """Generate a reflection based on the last step outcome."""
        what_worked = ""
        what_failed = ""
        next_strategy = ""

        if step.success:
            what_worked = f"Successfully executed {step.tool_name}: {step.observation_summary[:200]}"
            if not test_results or all(t.get("success", False) for t in test_results):
                next_strategy = "All checks passing. Proceed to finalize."
            else:
                last_test = test_results[-1] if test_results else {}
                what_failed = f"Test failure: {last_test.get('stderr', '')[:200]}"
                next_strategy = "Review test failures and fix remaining issues."
        else:
            what_failed = f"Step failed: {step.error[:200]}"
            next_strategy = "Retry with corrected approach or modify the target file."

        return Reflection(
            previous_action=step.tool_name,
            what_worked=what_worked,
            what_failed=what_failed,
            next_strategy=next_strategy,
        )

    def reflect_mock(self, step: ReActStep, task_prompt: str) -> Reflection:
        """Generate a mock reflection for MOCK_LLM mode."""
        return Reflection(
            previous_action=step.tool_name,
            what_worked=f"Mock mode: completed action for '{task_prompt[:100]}'",
            what_failed="",
            next_strategy="Continue with mock pipeline to verification.",
        )

    def format_reflection_md(self, reflections: list[Reflection]) -> str:
        """Format all reflections as a markdown document."""
        lines = ["# Reflection\n"]
        for i, r in enumerate(reflections, 1):
            lines.extend([
                f"## Round {i}",
                f"- **Previous Action**: {r.previous_action}",
                f"- **What Worked**: {r.what_worked or '_none_'}",
                f"- **What Failed**: {r.what_failed or '_none_'}",
                f"- **Next Strategy**: {r.next_strategy}",
                "",
            ])
        return "\n".join(lines)
