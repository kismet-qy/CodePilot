"""Tests for Edit Policy v0.2.2."""
import pytest
from codepilot.tools.edit_policy import (
    select_edit_policy, EditPolicy,
    REPLACE_FUNCTION, APPLY_PATCH, WHOLE_FILE_REWRITE, OLD_STRING_REPLACE,
)


class TestEditPolicy:
    def test_python_bugfix_prefers_replace_function(self):
        policy = select_edit_policy(
            "deepseek-chat", "bugfix", "test.py", 500,
            language="python", function_name="parse_user",
        )
        assert REPLACE_FUNCTION in policy.preferred_methods
        assert policy.allow_function_replace is True

    def test_deepseek_demotes_old_string(self):
        policy = select_edit_policy(
            "deepseek-chat", "bugfix", "test.py", 500,
            language="python",
        )
        assert OLD_STRING_REPLACE not in policy.preferred_methods
        assert OLD_STRING_REPLACE in policy.fallback_methods
        assert "DeepSeek" in policy.reason

    def test_small_file_allows_whole_file_rewrite(self):
        policy = select_edit_policy(
            "deepseek-chat", "bugfix", "test.py", 3000,
            language="python",
        )
        assert policy.allow_whole_file_rewrite is True
        assert WHOLE_FILE_REWRITE in policy.preferred_methods

    def test_multi_file_prefers_apply_patch(self):
        policy = select_edit_policy(
            "deepseek-chat", "multi_file_bugfix", "test.py", 2000,
        )
        assert APPLY_PATCH in policy.preferred_methods

    def test_old_string_not_sole_preferred(self):
        policy = select_edit_policy(
            "non-deepseek-model", "unknown", "test.txt", 1000,
        )
        # old_string should never be the only preferred method
        assert policy.preferred_methods != [OLD_STRING_REPLACE]

    def test_policy_has_all_fields(self):
        policy = select_edit_policy("deepseek-chat", "bugfix", "x.py", 100)
        assert policy.model_name
        assert policy.task_type
        assert policy.preferred_methods
        assert policy.fallback_methods
        assert isinstance(policy.allow_old_string_replace, bool)
        assert policy.reason
