"""Tests for async_service."""

import asyncio
import pytest

from async_service import fetch_user_name


def test_fetch_user_name() -> None:
    name = asyncio.run(fetch_user_name(1))
    assert name == "Alice"
    assert isinstance(name, str)


def test_fetch_user_name_unknown() -> None:
    name = asyncio.run(fetch_user_name(999))
    assert name == "Unknown"
    assert isinstance(name, str)
