"""
ContextPolicy - defines thresholds for when content should become artifacts.
"""

from __future__ import annotations


class ContextPolicy:
    """Configuration for when content should be offloaded to artifacts."""

    file_content_threshold: int = 2000     # chars
    test_output_threshold: int = 3000      # chars
    diff_threshold: int = 3000             # chars
    observation_threshold: int = 2000      # chars
    llm_response_threshold: int = 4000     # chars

    def __init__(self, **kwargs) -> None:
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
