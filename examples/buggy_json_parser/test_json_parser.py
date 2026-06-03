"""Tests for json_parser."""

from json_parser import parse_user


def test_parse_user_with_name() -> None:
    result = parse_user('{"name": "Alice", "age": 30}')
    assert result == {"name": "Alice", "age": 30}


def test_parse_user_missing_name() -> None:
    result = parse_user('{"age": 25}')
    assert result == {"name": "unknown", "age": 25}


def test_parse_user_empty() -> None:
    result = parse_user("{}")
    assert result == {"name": "unknown", "age": 0}
