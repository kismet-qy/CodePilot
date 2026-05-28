"""Token utility functions."""

DEFAULT_EXPIRY = 7200  # 2 hours


def get_token_expiry() -> int:
    """Get the default token expiry in seconds."""
    return DEFAULT_EXPIRY
