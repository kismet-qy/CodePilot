"""Tests for user model."""
from user_model import create_user
from validators import validate_email


def test_validation_consistency():
    """Email rejected by validators should also be rejected by create_user."""
    bad_email = "not-an-email"
    assert validate_email(bad_email) is False, "validators should reject this email"
    try:
        create_user("Test", bad_email)
        assert False, "create_user should have raised ValueError for bad email"
    except ValueError:
        pass  # Expected


def test_create_user_valid_email():
    user = create_user("Alice", "alice@example.com")
    assert user["name"] == "Alice"
    assert user["email"] == "alice@example.com"
