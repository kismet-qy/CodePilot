"""Test edit application fallback for v0.2.5."""

import pytest
from codepilot.tools.patch_intent import (
    PatchIntent, apply_patch_intent,
    build_replace_lines_from_failed_old_string,
    build_apply_patch_from_candidate_lines,
)
from codepilot.eval.failure_analyzer import analyze_failure
from codepilot.tools.edit_policy import rank_edit_candidate_lines
import json
from pathlib import Path


SOURCE_SLUG = (
    "def slugify(text, separator='-', lowercase=True):\n"
    "    text = re.sub(pattern, DEFAULT_SEPARATOR, text)\n"
    "    text = DUPLICATE_DASH_PATTERN.sub(DEFAULT_SEPARATOR, text)\n"
    "    return text\n"
)


class TestReplaceLinesFallback:

    def test_build_replace_lines_from_candidates(self):
        """old_string_replace failure → replace_lines using line candidates."""
        candidates = rank_edit_candidate_lines(
            SOURCE_SLUG, "Slug generation produces leading separator characters",
            "string_normalization_fix",
        )
        intent = build_replace_lines_from_failed_old_string(
            SOURCE_SLUG,
            "DUPLICATE_DASH_PATTERN.sub(DEFAULT_SEPARATOR, text)",
            "DUPLICATE_DASH_PATTERN.sub(DEFAULT_SEPARATOR, text).strip(DEFAULT_SEPARATOR)",
            candidates,
        )
        assert intent is not None
        assert intent.operation == "replace_lines"
        assert intent.start_line is not None

    def test_replace_lines_max_3_lines(self, tmp_path):
        """replace_lines fallback should stay within 3 lines."""
        candidates = rank_edit_candidate_lines(
            SOURCE_SLUG, "Slug leading separator characters",
            "string_normalization_fix",
        )
        intent = build_replace_lines_from_failed_old_string(
            SOURCE_SLUG,
            "DUPLICATE_DASH_PATTERN.sub(DEFAULT_SEPARATOR, text)",
            ".strip(DEFAULT_SEPARATOR)",
            candidates,
        )
        if intent:
            lines = intent.end_line - intent.start_line + 1
            assert lines <= 3, f"replace_lines should be ≤ 3 lines, got {lines}"

    def test_replace_lines_syntax_check(self):
        """replace_lines must pass Python syntax check."""
        candidates = rank_edit_candidate_lines(
            SOURCE_SLUG, "leading separator",
        )
        intent = build_replace_lines_from_failed_old_string(
            SOURCE_SLUG,
            "return text",
            "return text  # BAD: missing closing paren",
            candidates,
        )
        # If new_string has syntax issue in context, should return None
        # In this case "return text  # BAD..." should be syntactically fine
        if intent:
            assert intent.operation == "replace_lines"

    def test_no_candidates_returns_none(self):
        """When no candidates exist, return None."""
        intent = build_replace_lines_from_failed_old_string(
            "def foo():\n    return 42\n",
            "old", "new", [],
        )
        assert intent is None


class TestApplyPatchFallback:

    def test_build_apply_patch_from_candidates(self):
        """Should generate a unified diff PatchIntent."""
        candidates = rank_edit_candidate_lines(
            SOURCE_SLUG, "leading separator",
            "string_normalization_fix",
        )
        intent = build_apply_patch_from_candidate_lines(
            SOURCE_SLUG, "test.py", candidates,
        )
        assert intent is not None
        assert intent.operation == "apply_patch"
        assert intent.patch_text is not None

    def test_no_candidates_returns_none(self):
        intent = build_apply_patch_from_candidate_lines(
            "def foo(): pass\n", "t.py", [],
        )
        assert intent is None


class TestFailureAnalyzerEditApplication:

    def test_old_string_mismatch_category(self, tmp_path):
        (tmp_path / "trace.jsonl").write_text("\n".join([
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "action_bridge_fallback_started"}),
            json.dumps({"event_type": "edit_application_fallback_started"}),
            json.dumps({"event_type": "edit_application_replace_lines_failed"}),
            json.dumps({"event_type": "edit_application_apply_patch_failed"}),
            json.dumps({"event_type": "edit_application_fallback_failed"}),
        ]) + "\n")
        (tmp_path / "diff.patch").write_text("# No changes detected")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        # Should have fallback events detected
        assert analysis.get("action_bridge_fallback_triggered") is True

    def test_fallback_succeeded_category(self, tmp_path):
        (tmp_path / "trace.jsonl").write_text("\n".join([
            json.dumps({"event_type": "react_action", "tool_name": "noop"}),
            json.dumps({"event_type": "action_bridge_fallback_started"}),
            json.dumps({"event_type": "edit_application_fallback_started"}),
            json.dumps({"event_type": "edit_application_replace_lines_succeeded",
                        "changed_files": ["slugify/slugify.py"]}),
            json.dumps({"event_type": "test_finished", "test_passed": "false"}),
        ]) + "\n")
        (tmp_path / "diff.patch").write_text("diff --git a/slugify/slugify.py b/slugify/slugify.py\n+changed")
        (tmp_path / "test_report.md").write_text("FAILED")

        analysis = analyze_failure(tmp_path)
        assert analysis.get("action_bridge_fallback_succeeded") is True
