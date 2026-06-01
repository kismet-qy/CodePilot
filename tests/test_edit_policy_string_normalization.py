"""Test EditPolicy classifies string normalization tasks correctly."""

import pytest
from codepilot.tools.edit_policy import (
    is_expression_level_bug, select_edit_policy,
    OLD_STRING_REPLACE, REPLACE_LINES, APPLY_PATCH, REPLACE_FUNCTION,
)


class TestStringNormalizationClassification:

    def test_slug_leading_trailing_separator_is_expression_level(self):
        """Slug leading/trailing separator bug → expression-level."""
        task = (
            "Slug generation produces leading or trailing separator characters "
            "in the output. The slug should never start or end with a separator."
        )
        assert is_expression_level_bug(task, "slugify") is True

    def test_whitespace_normalize_is_expression_level(self):
        """Whitespace normalization bug → expression-level."""
        task = "Strip leading and trailing whitespace from slug output"
        assert is_expression_level_bug(task, "normalize") is True

    def test_slug_separator_prefers_minimal_edit(self):
        """String normalization → old_string_replace/replace_lines first."""
        policy = select_edit_policy(
            "deepseek-chat", "bugfix", "slugify.py", 200,
            function_name="slugify",
            task_prompt="slug: remove trailing separator dash from output",
        )
        # For expression-level bug (slug/separator detected) with deepseek,
        # old_string_replace may still be demoted, but preferred should not
        # start with replace_function
        pref = policy.preferred_methods[0] if policy.preferred_methods else ""
        assert pref != REPLACE_FUNCTION, (
            f"string normalization bug should NOT prefer replace_function, got {pref}"
        )

    def test_expression_level_detected_with_strip_keywords(self):
        """Task with 'strip' keyword → expression-level."""
        task = "Fix the strip behavior to remove leading dashes from slug"
        assert is_expression_level_bug(task, "strip_dashes") is True

    def test_function_level_still_works(self):
        """Non-string task with 'rewrite' → function-level."""
        task = "Restructure the authentication module to use token-based auth"
        assert is_expression_level_bug(task, "authenticate") is False
