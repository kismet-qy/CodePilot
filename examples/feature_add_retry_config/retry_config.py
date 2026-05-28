"""Retry configuration module."""

# TODO: Feature - support max_retries default and user configuration


def get_retry_count(config: dict = None) -> int:
    """Get the retry count from config or return default."""
    # TODO: Implement max_retries with configurable default
    return 3  # hardcoded, should be configurable


def should_retry(attempt: int, config: dict = None) -> bool:
    """Check if we should retry based on attempt count."""
    max_retries = get_retry_count(config)
    return attempt < max_retries
