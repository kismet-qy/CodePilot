"""Test target function inference with multi-signal ranking."""

import pytest
from codepilot.tools.edit_policy import (
    infer_target_function, TargetFunctionResult,
    rank_edit_candidate_lines,
    _extract_called_functions_from_tests,
    _extract_imported_functions_from_tests,
)


SLUGIFY_SOURCE = (
    "def smart_truncate(string, max_length=0, word_boundary=False, "
    "separator=' ', save_order=False):\n"
    "    string = string.strip(separator)\n"
    "    return string\n\n"
    "def slugify(text, entities=True, decimal=True, hexadecimal=True,\n"
    "           max_length=0, word_boundary=False, separator='-',\n"
    "           save_order=False, stopwords=(), regex_pattern=None,\n"
    "           lowercase=True, replacements=(), allow_unicode=False):\n"
    "    text = re.sub(pattern, DEFAULT_SEPARATOR, text)\n"
    "    text = DUPLICATE_DASH_PATTERN.sub(DEFAULT_SEPARATOR, text)\n"
    "    return text\n"
)

SLUGIFY_TEST = (
    "from slugify import slugify\n\n"
    "class TestSmoke:\n"
    "    def test_leading(self):\n"
    "        r = slugify('  hello')\n"
    "        assert r == 'hello'\n"
    "    def test_trailing(self):\n"
    "        r = slugify('hello  ')\n"
    "        assert r == 'hello'\n"
)


class TestExtractFromTests:

    def test_extract_calls(self):
        calls = _extract_called_functions_from_tests("slugify('hello')\nassert 1 == 1")
        assert "slugify" in calls

    def test_extract_imports(self):
        imports = _extract_imported_functions_from_tests(
            "from slugify import slugify\nfrom foo import bar")
        assert "slugify" in imports
        assert "bar" in imports

    def test_extract_attribute_calls(self):
        calls = _extract_called_functions_from_tests("parser.parse_user(data)")
        assert "parse_user" in calls


class TestInferTargetFunction:

    def test_slugify_over_smart_truncate_via_test_call(self):
        """slugify called in tests → slugify should be selected, not smart_truncate."""
        result = infer_target_function(
            task_prompt="Slug generation produces leading or trailing separator characters.",
            test_code=SLUGIFY_TEST, source_code=SLUGIFY_SOURCE,
        )
        assert result.function_name == "slugify", (
            f"should select slugify (called in tests), got {result.function_name}. "
            f"signals={result.signals}"
        )

    def test_slugify_from_import(self):
        """slugify imported in tests → slugify preferred."""
        result = infer_target_function(
            task_prompt="Fix slug generation for trailing dashes",
            test_code="from slugify import slugify\nslugify('x')",
            source_code=SLUGIFY_SOURCE,
        )
        assert result.function_name == "slugify", (
            f"got {result.function_name}, signals={result.signals}"
        )

    def test_parse_user_still_works(self):
        result = infer_target_function(
            task_prompt="Fix parse_user in json_parser.py to handle missing name",
            file_path="json_parser.py",
        )
        assert result.function_name == "parse_user", (
            f"got {result.function_name}"
        )

    def test_explicit_name_in_task(self):
        """When task explicitly names a function, it should be selected."""
        result = infer_target_function(
            task_prompt="Fix the slugify function to strip leading separators",
            source_code=SLUGIFY_SOURCE,
        )
        assert result.function_name == "slugify"

    def test_no_signals_no_false_positive(self):
        """When no signals, should not pick a helper function."""
        result = infer_target_function(
            task_prompt="Fix something",
            source_code=SLUGIFY_SOURCE,
        )
        # Without signals, should prefer non-helper or return low confidence
        if result.function_name:
            assert result.function_name != "smart_truncate", (
                f"should not pick helper smart_truncate without signals, got {result.function_name}"
            )

    def test_returns_result_type(self):
        result = infer_target_function(
            task_prompt="Fix parse_user to handle missing fields",
            file_path="json_parser.py",
        )
        assert isinstance(result, TargetFunctionResult)
        assert hasattr(result, "confidence")
        assert hasattr(result, "signals")


class TestRankEditCandidateLines:

    def test_ranks_separator_cleanup_lines(self):
        candidates = rank_edit_candidate_lines(
            SLUGIFY_SOURCE,
            task_prompt="Slug generation produces leading separator characters",
            skill_name="string_normalization_fix",
        )
        assert len(candidates) >= 1
        # Lines with DEFAULT_SEPARATOR + sub + strip should rank highly
        top_line_texts = [c["line_text"] for c in candidates[:3]]
        combined = " ".join(top_line_texts).lower()
        assert any(k in combined for k in ("default_separator", "strip", "separator")), (
            f"top candidates should include separator/strip lines: {candidates[:3]}"
        )

class TestTiebreak:

    def test_imported_and_called_wins_over_cli_helper(self):
        """slugify imported AND called in test beats parse_args (CLI helper)."""
        test_code = "from slugify import slugify\n\ndef test_foo():\n    assert slugify('x') == 'x'\n"
        source_code = (
            "def parse_args(argv=None):\n    return {}\n\n"
            "def slugify_params(args):\n    return args\n\n"
            "def smart_truncate(s, max_length=0, separator=' '):\n    return s\n\n"
            "def slugify(text, separator='-', lowercase=True):\n    return text\n"
        )
        result = infer_target_function(
            task_prompt="Slug generation produces leading separator characters.",
            source_code=source_code, test_code=test_code,
            file_path="slugify/slugify.py",
        )
        assert result.function_name == "slugify", (
            f"imported_and_called slugify should win, got {result.function_name}. "
            f"signals={result.signals}"
        )

    def test_public_api_name_match_tiebreak(self):
        """When no test calls, file_stem match breaks the tie."""
        source = "def helper(x):\n    return x\n\ndef slugify(text):\n    return text\n"
        result = infer_target_function(
            task_prompt="Fix something",
            source_code=source, file_path="slugify/slugify.py",
        )
        assert result.function_name == "slugify", (
            f"file_stem match should select slugify, got {result.function_name}"
        )

    def test_parse_args_still_wins_when_test_directly_calls_it(self):
        """If test directly imports AND calls parse_args, it should win."""
        test_code = "from slugify import parse_args\n\ndef test_cli():\n    parse_args([])\n"
        source = "def slugify(text):\n    return text\n\ndef parse_args(argv=None):\n    return {}\n"
        result = infer_target_function(
            task_prompt="Fix CLI argument parsing",
            source_code=source, test_code=test_code, file_path="slugify/__main__.py",
        )
        assert result.function_name == "parse_args", (
            f"parse_args imported_and_called should win, got {result.function_name}"
        )

    def test_non_helper_over_helper(self):
        """When scores tie, non-helper should beat helper."""
        source = "def smart_truncate(s):\n    return s\n\ndef my_api(text):\n    return text\n"
        result = infer_target_function(
            task_prompt="Fix the function",
            source_code=source,
        )
        if result.function_name:
            assert result.function_name != "smart_truncate", (
                f"non-helper should beat helper smart_truncate, got {result.function_name}"
            )

    def test_json_parser_still_works_with_new_logic(self):
        """parse_user known pattern still works."""
        result = infer_target_function(
            task_prompt="Fix parse_user KeyError in json_parser",
            file_path="json_parser.py",
        )
        assert result.function_name == "parse_user"


    def test_no_relevant_lines_returns_empty(self):
        candidates = rank_edit_candidate_lines(
            "def foo():\n    return 42\n",
            task_prompt="Fix the bug",
        )
        assert candidates == []
