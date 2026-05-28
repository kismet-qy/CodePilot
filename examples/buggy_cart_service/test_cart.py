"""Tests for cart service."""
from cart import calculate_cart_total


def test_cart_with_discount():
    """Cart total should apply discount from pricing module."""
    items = [
        {"price": 100, "quantity": 1, "discount": 20},
        {"price": 50, "quantity": 2, "discount": 10},
    ]
    # Expected: 100 * 0.80 + 100 * 0.90 = 80 + 90 = 170
    expected = 170.0
    result = calculate_cart_total(items)
    assert abs(result - expected) < 0.01, f"Expected {expected}, got {result}"


def test_cart_no_discount():
    items = [{"price": 100, "quantity": 1}]
    assert calculate_cart_total(items) == 100.0
