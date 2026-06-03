"""Tests for string_utils."""

from string_utils import is_palindrome


def test_is_palindrome() -> None:
    assert is_palindrome("radar") is True
    assert is_palindrome("Level") is True
    assert is_palindrome("hello") is False
    assert is_palindrome("A") is True
