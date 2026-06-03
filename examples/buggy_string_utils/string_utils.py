"""String utility functions - contains intentional bugs for CodePilot to fix."""


def is_palindrome(s: str) -> bool:
    """Check if a string reads the same forwards and backwards."""
    # BUG: does not ignore case
    return s == s[::-1]
