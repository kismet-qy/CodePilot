"""Test EditPolicy for algorithm boundary tasks."""

from codepilot.tools.edit_policy import is_expression_level_bug, select_edit_policy, REPLACE_FUNCTION


def test_hamming_unequal_length_is_expression_level():
    task = "Hamming distance returns 0 for unequal-length strings."
    assert is_expression_level_bug(task, "Hamming") is True


def test_preferred_methods_exclude_whole_file_rewrite():
    policy = select_edit_policy(
        "deepseek-chat", "bugfix", "edit_based.py", 500,
        function_name="Hamming",
        task_prompt="Hamming distance returns 0 for unequal-length strings.",
    )
    assert "whole_file_rewrite" not in policy.preferred_methods, (
        f"algorithm boundary should not use whole_file_rewrite, got {policy.preferred_methods}"
    )


def test_replace_function_is_fallback():
    policy = select_edit_policy(
        "deepseek-chat", "bugfix", "edit_based.py", 500,
        function_name="Hamming",
        task_prompt="Fix Hamming unequal length distance.",
    )
    pref = policy.preferred_methods[0] if policy.preferred_methods else ""
    assert pref != REPLACE_FUNCTION, (
        f"replace_function should be fallback, not preferred: {pref}"
    )
