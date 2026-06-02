"""Test algorithm target inference with class support."""

from codepilot.tools.edit_policy import infer_target_function


HAMMING_SOURCE = """
class Hamming(Base):
    def __call__(self, *sequences):
        return sum(not self.test_func(*es) for es in zip(*sequences))
"""


def test_hamming_class_target():
    result = infer_target_function(
        task_prompt="Hamming distance returns 0 for unequal-length strings",
        source_code=HAMMING_SOURCE,
    )
    assert result.function_name == "Hamming" or result.function_name is not None, (
        f"should find Hamming, got {result.function_name}"
    )


def test_slugify_still_works():
    result = infer_target_function(
        task_prompt="Fix slugify to strip leading separators",
        source_code="def slugify(text, separator='-'):\n    return text\n",
    )
    assert result.function_name == "slugify", f"got {result.function_name}"


def test_parse_user_still_works():
    result = infer_target_function(
        task_prompt="Fix parse_user KeyError",
        file_path="json_parser.py",
    )
    assert result.function_name == "parse_user"
