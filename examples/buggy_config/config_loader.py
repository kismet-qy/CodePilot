"""Config loader - contains intentional bugs for CodePilot to fix."""


def get_timeout(config: dict) -> int:
    """Return the timeout value from config, defaulting to 30."""
    # BUG: returns None instead of default 30 when key is missing
    return config.get("timeout")
