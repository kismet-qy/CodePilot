"""Tests for order_total."""

from order_total import calculate_total


def test_calculate_total_no_discount() -> None:
    items = [{"price": 10.0, "quantity": 2}]
    assert calculate_total(items) == 20.0


def test_calculate_total_with_discount() -> None:
    items = [{"price": 100.0, "quantity": 1, "discount": 20}]
    assert calculate_total(items) == 80.0


def test_calculate_total_multiple_items() -> None:
    items = [
        {"price": 10.0, "quantity": 2, "discount": 50},
        {"price": 50.0, "quantity": 1},
    ]
    assert calculate_total(items) == 60.0


def test_calculate_total_empty() -> None:
    assert calculate_total([]) == 0.0
