"""Extra tests for JSON parser - missing fields."""

import pytest
from json_parser import parse_user, parse_user_safe


def test_parse_user_missing_name():
    """parse_user should raise KeyError when 'name' is missing."""
    data = {"email": "test@example.com"}
    with pytest.raises(KeyError):
        parse_user(data)


def test_parse_user_safe_missing_name():
    """parse_user_safe should use default when 'name' is missing."""
    data = {"email": "test@example.com"}
    result = parse_user_safe(data)
    assert result["name"] == "unknown"


def test_parse_user_safe_missing_email():
    data = {"name": "Alice"}
    result = parse_user_safe(data)
    assert result["email"] == ""


def test_parse_user_safe_all_missing():
    result = parse_user_safe({})
    assert result["name"] == "unknown"
    assert result["email"] == ""
