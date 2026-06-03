"""Tests for config_loader."""

from config_loader import get_timeout


def test_get_timeout_present() -> None:
    assert get_timeout({"timeout": 60}) == 60


def test_get_timeout_missing_defaults_to_30() -> None:
    assert get_timeout({}) == 30


def test_get_timeout_zero() -> None:
    assert get_timeout({"timeout": 0}) == 0
