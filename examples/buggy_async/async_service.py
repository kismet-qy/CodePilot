"""Async service - contains intentional bugs for CodePilot to fix."""


async def _fetch_user_name_from_db(user_id: int) -> str:
    """Mock async database fetch."""
    users = {1: "Alice", 2: "Bob"}
    return users.get(user_id, "Unknown")


async def fetch_user_name(user_id: int) -> str:
    """Fetch a user's name from the database."""
    # BUG: missing await, returns coroutine instead of string
    return _fetch_user_name_from_db(user_id)
