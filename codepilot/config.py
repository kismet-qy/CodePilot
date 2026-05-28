"""
CodePilot configuration - environment variables and settings.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    """CodePilot configuration from environment variables."""

    # LLM settings (supports both CODEPILOT_* and OPENAI_* prefixes)
    model: str = field(default_factory=lambda: (
        os.getenv("CODEPILOT_MODEL")
        or os.getenv("OPENAI_MODEL")
        or "deepseek-chat"
    ))
    base_url: Optional[str] = field(default_factory=lambda: (
        os.getenv("CODEPILOT_BASE_URL")
        or os.getenv("OPENAI_BASE_URL")
    ))
    api_key: Optional[str] = field(default_factory=lambda: (
        os.getenv("CODEPILOT_API_KEY")
        or os.getenv("OPENAI_API_KEY")
    ))

    # Mode
    mock_llm: bool = field(default_factory=lambda: os.getenv("MOCK_LLM", "").lower() == "true")

    # Paths
    runs_dir: Path = field(default_factory=lambda: Path(os.getenv("CODEPILOT_RUNS_DIR", "runs")))

    # Limits
    max_rounds: int = field(default_factory=lambda: int(os.getenv("CODEPILOT_MAX_ROUNDS", "6")))

    # Strategy
    mode: str = field(default_factory=lambda: os.getenv("CODEPILOT_MODE", "naive"))

    @classmethod
    def from_env(cls) -> "Config":
        """Create Config from environment variables."""
        return cls()

    def real_llm_ready(self) -> bool:
        """Check if real LLM mode has all required configuration."""
        return bool(self.api_key and self.base_url)
