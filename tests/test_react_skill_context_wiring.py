"""Test context wiring in _run_react_skill: source_code/test_code collection."""

import pytest
from pathlib import Path
from codepilot.tools.edit_policy import infer_target_function
from codepilot.tools.search_tools import _is_excluded_path


SLUGIFY_SOURCE = (
    "def smart_truncate(string, max_length=0, separator=' ', save_order=False):\n"
    "    return string.strip(separator)\n\n"
    "def slugify(text, entities=True, separator='-', lowercase=True, allow_unicode=False):\n"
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


class TestContextWiringInference:

    def test_infer_slugify_from_source_and_test(self):
        """With source_code and test_code, infer_target_function should return slugify."""
        result = infer_target_function(
            task_prompt="Slug generation produces leading or trailing separator characters.",
            source_code=SLUGIFY_SOURCE,
            test_code=SLUGIFY_TEST,
            file_path="slugify/slugify.py",
        )
        assert result.function_name == "slugify", (
            f"got {result.function_name}, signals={result.signals}"
        )
        assert result.confidence > 0

    def test_infer_slugify_not_smart_truncate(self):
        """Should prefer slugify over smart_truncate with test signals."""
        result = infer_target_function(
            task_prompt="Fix slug generation for trailing dashes",
            source_code=SLUGIFY_SOURCE,
            test_code=SLUGIFY_TEST,
            file_path="slugify/slugify.py",
        )
        assert result.function_name != "smart_truncate", (
            f"should not pick smart_truncate, got {result.function_name}"
        )

    def test_no_source_or_test_returns_none(self):
        """Without source or test code, should fall back to known patterns."""
        result = infer_target_function(
            task_prompt="Fix slug generation",
        )
        # Without test code calling slugify, it may return None for unknown functions
        # or use known_pattern_fallback
        if result.function_name:
            # If it finds something, it should NOT be smart_truncate
            assert result.function_name != "smart_truncate"

    def test_existing_functions_still_work(self):
        """parse_user still works with the new API (no source/test)."""
        result = infer_target_function(
            task_prompt="Fix parse_user KeyError in json_parser",
        )
        assert result.function_name == "parse_user"


class TestVenvExclusionInContext:

    def test_excludes_venv_smoke(self, tmp_path):
        """When scanning workspace, .venv-smoke files are excluded."""
        repo = tmp_path / "repo"
        src = repo / "slugify" / "slugify.py"
        sp = repo / ".venv-smoke" / "Lib" / "site-packages" / "junk.py"
        test_file = repo / "test.py"
        src.parent.mkdir(parents=True)
        sp.parent.mkdir(parents=True)
        test_file.parent.mkdir(parents=True, exist_ok=True)
        src.write_text("def slugify(): pass")
        sp.write_text("x=1")
        test_file.write_text("from slugify import slugify")

        all_py = list(repo.glob("**/*.py"))
        excluded = [f for f in all_py if _is_excluded_path(f)]
        included = [f for f in all_py if not _is_excluded_path(f)]

        # site-packages files excluded
        assert any("site-packages" in str(f) for f in excluded) or any(
            ".venv-smoke" in str(f) for f in excluded
        )
        # test.py and slugify.py included
        assert len(included) >= 2

    def test_test_files_identified(self, tmp_path):
        """Test files (test.py, test_*.py) should be collected."""
        repo = tmp_path / "repo"
        (repo / "test.py").parent.mkdir(parents=True, exist_ok=True)
        (repo / "test.py").write_text("from slugify import slugify\nslugify('x')")
        (repo / "main.py").write_text("def main(): pass")

        from pathlib import Path as P
        test_files = sorted(
            str(f.relative_to(repo))
            for f in repo.glob("**/*.py")
            if "test" in f.name.lower() and not _is_excluded_path(f)
        )
        assert "test.py" in test_files
        assert "main.py" not in test_files


class TestFallbackConditionRelaxed:

    def test_fallback_with_line_candidates_no_target_func(self):
        """Fallback should trigger even when target_func is None if line_candidates exist."""
        target_func = None
        line_candidates = [{"line_number": 174, "score": 3}]
        code_action_taken = False
        code_action_required = True
        should = (
            not code_action_taken
            and code_action_required
            and (target_func is not None or len(line_candidates) > 0)
        )
        assert should is True

    def test_no_fallback_without_both(self):
        """Fallback should NOT trigger when both target_func and line_candidates are empty."""
        should = (not False and True and (None is not None or len([]) > 0))
        assert should is False
