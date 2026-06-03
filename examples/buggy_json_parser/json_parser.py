"""JSON parser utilities - contains intentional bugs for CodePilot to fix."""

import json


def parse_user(json_text: str) -> dict:
    """Parse user JSON and return normalized user info."""
    data = json.loads(json_text)
    # BUG: raises KeyError when name is missing, should default to unknown
    return {"name": data["name"], "age": data.get("age", 0)}
