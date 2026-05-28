"""Tests for app module."""
# BUG: The test should verify the import works correctly
import sys
import pytest


def test_app_imports():
    """Test that app module can be imported without ImportError."""
    try:
        from app import main
        assert callable(main)
    except ImportError as e:
        pytest.fail(f"Import failed: {e}")


def test_main_returns_greeting():
    try:
        from app import main
        result = main()
        assert "Hello" in result
    except ImportError:
        pytest.skip("Import error prevents this test")
