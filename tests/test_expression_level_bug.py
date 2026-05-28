"""Tests for expression-level bug detection and fallback routing."""
import pytest
from pathlib import Path
import tempfile

from codepilot.tools.edit_policy import (
    select_edit_policy, is_expression_level_bug,
    REPLACE_FUNCTION, OLD_STRING_REPLACE,
)


class TestExpressionLevelDetection:
    def test_json_parser_is_expression_level(self):
        assert is_expression_level_bug("Fix parse_user KeyError", "parse_user") is True

    def test_string_utils_is_expression_level(self):
        assert is_expression_level_bug("Fix is_palindrome case sensitivity", "is_palindrome") is True

    def test_config_default_is_expression_level(self):
        assert is_expression_level_bug("Fix get_timeout default value", "get_timeout") is True

    def test_calculator_is_expression_level(self):
        assert is_expression_level_bug("Fix calculator divide bug replace * with /", "divide") is True

    def test_refactor_is_not_expression_level(self):
        assert is_expression_level_bug("Restructure the auth flow", "authenticate") is False

    def test_feature_addition_is_not_expression_level(self):
        assert is_expression_level_bug("Add --verbose flag to cli", "main") is False


class TestEditPolicyRouting:
    def test_expression_bug_prefers_old_string(self):
        policy = select_edit_policy(
            "deepseek-chat", "bugfix", "json_parser.py", 500,
            language="python", function_name="parse_user",
            task_prompt="Fix parse_user KeyError data[\"name\"]",
        )
        # parse_user KeyError IS expression-level → old_string should be first
        assert policy.preferred_methods[0] == OLD_STRING_REPLACE

    def test_non_expression_bug_prefers_replace_function(self):
        policy = select_edit_policy(
            "deepseek-chat", "bugfix", "unknown.py", 500,
            language="python", function_name="unknown_func",
        )
        # unknown_func with no expression indicators → replace_function
        assert REPLACE_FUNCTION in policy.preferred_methods[:2]

    def test_expression_bug_has_replace_function_as_fallback(self):
        policy = select_edit_policy(
            "deepseek-chat", "bugfix", "json_parser.py", 500,
            language="python", function_name="parse_user",
            task_prompt="Fix parse_user KeyError data[\"name\"]",
        )
        assert REPLACE_FUNCTION in policy.fallback_methods
