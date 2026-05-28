"""Extra tests for calculator edge cases."""

import pytest
from calculator import add, subtract, multiply, divide


def test_add_negative():
    assert add(-1, -2) == -3


def test_subtract_result_negative():
    assert subtract(1, 5) == -4


def test_multiply_by_zero():
    assert multiply(100, 0) == 0


def test_divide_by_zero():
    """Divide by zero should raise ZeroDivisionError or return inf/nan."""
    with pytest.raises(ZeroDivisionError):
        divide(10, 0)


def test_divide_negative_by_negative():
    assert divide(-10, -2) == 5
