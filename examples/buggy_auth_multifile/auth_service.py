"""Auth service - token generation and validation."""

from token_utils import get_token_expiry


def create_token(user_id: str) -> dict:
    """Create an auth token for a user."""
    # BUG: expiry calculated inconsistently with token_utils
    import time
    token = {
        "user_id": user_id,
        "created_at": int(time.time()),
        "expires_at": int(time.time()) + 3600,  # 1 hour - should use token_utils
    }
    return token


def validate_token(token: dict) -> bool:
    """Validate an auth token."""
    import time
    now = int(time.time())
    return token.get("expires_at", 0) > now
