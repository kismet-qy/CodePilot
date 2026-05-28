"""Tests for auth service."""
from auth_service import create_token, validate_token
from token_utils import get_token_expiry


def test_consistency_with_token_utils():
    """Token expiry should match token_utils.get_token_expiry()."""
    token = create_token("user_1")
    expected_expiry = get_token_expiry()
    actual_duration = token["expires_at"] - token["created_at"]
    assert actual_duration == expected_expiry, (
        f"Expiry mismatch: auth_service uses {actual_duration}s, "
        f"token_utils specifies {expected_expiry}s"
    )


def test_validate_token():
    token = create_token("user_1")
    assert validate_token(token) is True
