"""Shopping cart service."""

from pricing import apply_discount


def calculate_cart_total(items: list[dict]) -> float:
    """Calculate total price for all items in cart."""
    total = 0.0
    for item in items:
        # BUG: should call pricing.apply_discount on each line item
        price = item.get("price", 0)
        quantity = item.get("quantity", 1)
        total += price * quantity
    return total
