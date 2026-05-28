"""User model and creation."""

from validators import validate_email


def create_user(name: str, email: str) -> dict:
    """Create a new user record."""
    # BUG: email validation and creation use different rules
    if "@" not in email:
        raise ValueError("Invalid email: must contain @")

    return {
        "name": name,
        "email": email,
        "active": True,
    }
