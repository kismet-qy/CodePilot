"""Tests for buggy calculator."""

from calculator import add, subtract, multiply, divide


def test_add() -> None:
    assert add(1, 2) == 3
    assert add(-1, 1) == 0
    assert add(0, 0) == 0


def test_subtract() -> None:
    assert subtract(5, 3) == 2
    assert subtract(1, 1) == 0
    assert subtract(0, 5) == -5


def test_multiply() -> None:
    assert multiply(3, 4) == 12
    assert multiply(0, 5) == 0
    assert multiply(-2, 3) == -6


def test_divide() -> None:
    assert divide(6, 2) == 3
    assert divide(10, 4) == 2.5
    assert divide(0, 5) == 0
    assert divide(-6, 2) == -3
