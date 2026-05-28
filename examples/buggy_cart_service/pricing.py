"""Pricing utility functions."""


def apply_discount(price: float, discount_pct: float = 0) -> float:
    """Apply a percentage discount to a price."""
    return price * (1 - discount_pct / 100)
