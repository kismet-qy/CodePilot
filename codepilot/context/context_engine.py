"""
Context Engine - manages working context for prompts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from .artifact_store import ArtifactStore
from .compactor import Compactor
from .policies import ContextPolicy


class ContextEngine:
    """Builds and manages prompt context, offloading large content to artifacts."""

    def __init__(self, run_dir: Path, max_context_tokens: int = 128000) -> None:
        self.run_dir = run_dir
        self.artifact_store = ArtifactStore(run_dir / "artifacts")
        self.compactor = Compactor()
        self.policy = ContextPolicy()
        self._observations: list[str] = []
        self._file_summaries: list[str] = []
        self._test_summaries: list[str] = []
        self._diff_summaries: list[str] = []
        self._llm_responses: list[str] = []
        self._user_goal: str = ""
        self._plan: str = ""
        self.compact_count = 0

    def set_user_goal(self, goal: str) -> None:
        self._user_goal = goal

    def set_plan(self, plan: str) -> None:
        self._plan = plan

    def add_observation(self, observation: str) -> None:
        if len(observation) > self.policy.observation_threshold:
            artifact_id = self.artifact_store.save_artifact(
                "tool_output", observation,
                {"kind": "observation", "size": len(observation)},
            )
            self._observations.append(f"[Artifact:{artifact_id}] {observation[:200]}...")
        else:
            self._observations.append(observation)

    def add_file_summary(self, file_path: str, content: str) -> None:
        if len(content) > self.policy.file_content_threshold:
            artifact_id = self.artifact_store.save_artifact(
                "file_content", content,
                {"file_path": file_path, "size": len(content)},
            )
            self._file_summaries.append(f"[Artifact:{artifact_id}] {file_path}: {content[:200]}...")
        else:
            self._file_summaries.append(f"{file_path}: {content}")

    def add_test_summary(self, test_output: str) -> None:
        if len(test_output) > self.policy.test_output_threshold:
            artifact_id = self.artifact_store.save_artifact(
                "test_output", test_output,
                {"kind": "test_output", "size": len(test_output)},
            )
            self._test_summaries.append(f"[Artifact:{artifact_id}] Test output ({len(test_output)} chars)")
        else:
            self._test_summaries.append(test_output)

    def add_diff_summary(self, diff: str) -> None:
        if len(diff) > self.policy.diff_threshold:
            artifact_id = self.artifact_store.save_artifact(
                "diff", diff,
                {"kind": "diff", "size": len(diff)},
            )
            # Simple diff summary
            additions = diff.count("\n+")
            deletions = diff.count("\n-")
            self._diff_summaries.append(
                f"[Artifact:{artifact_id}] Diff: +{additions}/-{deletions} lines"
            )
        else:
            self._diff_summaries.append(diff)

    def add_llm_response(self, response: str, parse_error: bool = False) -> None:
        if parse_error:
            artifact_id = self.artifact_store.save_artifact(
                "llm_raw_response", response,
                {"kind": "llm_raw_response", "parse_error": True},
            )
            self._llm_responses.append(f"[Artifact:{artifact_id}] LLM raw response (parse error)")
        else:
            self._llm_responses.append(response[:500])

    def build_prompt_context(self) -> str:
        """Build the full prompt context string."""
        parts = []
        if self._user_goal:
            parts.append(f"## User Goal\n{self._user_goal}")
        if self._plan:
            parts.append(f"## Plan\n{self._plan}")
        if self._file_summaries:
            parts.append("## File Summaries\n" + "\n".join(self._file_summaries[-5:]))
        if self._diff_summaries:
            parts.append("## Recent Diffs\n" + "\n".join(self._diff_summaries[-3:]))
        if self._test_summaries:
            parts.append("## Test Results\n" + "\n".join(self._test_summaries[-3:]))
        if self._observations:
            parts.append("## Observations\n" + "\n".join(self._observations[-5:]))
        if self._llm_responses:
            parts.append("## LLM Responses\n" + "\n".join(self._llm_responses[-3:]))
        return "\n\n".join(parts)

    def get_context_snapshot(self) -> dict[str, Any]:
        """Save a snapshot of current context state."""
        return {
            "observations_count": len(self._observations),
            "file_summaries_count": len(self._file_summaries),
            "test_summaries_count": len(self._test_summaries),
            "diff_summaries_count": len(self._diff_summaries),
            "artifacts_count": len(self.artifact_store.list_artifacts()),
            "compact_count": self.compact_count,
        }

    def should_compact(self) -> bool:
        """Check if context should be compacted."""
        total = (
            len(self._observations) +
            len(self._file_summaries) +
            len(self._test_summaries) +
            len(self._diff_summaries)
        )
        return total > 20

    def compact(self) -> dict[str, Any]:
        """Compact context, preserving user goal, plan, and current state."""
        self.compact_count += 1
        self._observations = self._observations[-5:]
        self._file_summaries = self._file_summaries[-3:]
        self._test_summaries = self._test_summaries[-3:]
        self._diff_summaries = self._diff_summaries[-3:]

        return {
            "compact_count": self.compact_count,
            "observations_kept": len(self._observations),
            "file_summaries_kept": len(self._file_summaries),
        }
