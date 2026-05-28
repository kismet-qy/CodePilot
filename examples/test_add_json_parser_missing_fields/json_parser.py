"""JSON parser for user data."""


def parse_user(data: dict) -> dict:
    """Parse user data from a dictionary."""
    return {
        "name": data["name"],
        "email": data["email"],
    }


def parse_user_safe(data: dict) -> dict:
    """Parse user data safely with defaults."""
    return {
        "name": data.get("name", "unknown"),
        "email": data.get("email", ""),
    }
