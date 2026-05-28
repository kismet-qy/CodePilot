"""Tests for retry config."""
from retry_config import get_retry_count, should_retry


def test_default_retry_count():
    """Default max_retries should be 3."""
    assert get_retry_count() == 3


def test_custom_retry_count():
    """Custom config should override default."""
    custom = get_retry_count({"max_retries": 5})
    assert custom == 5


def test_should_retry():
    config = {"max_retries": 5}
    assert should_retry(0, config) is True
    assert should_retry(4, config) is True
    assert should_retry(5, config) is False


def test_empty_config_uses_default():
    assert get_retry_count({}) == 3
    assert get_retry_count(None) == 3
