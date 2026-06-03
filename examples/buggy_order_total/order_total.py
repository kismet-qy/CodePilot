"""Order total calculator - contains intentional bugs for CodePilot to fix."""


def calculate_total(items: list[dict]) -> float:
    """Calculate the total price for a list of items.

    Each item has: price (float), quantity (int), discount (float, optional percentage).
    """
    total = 0.0
    for item in items:
        line_total = item["price"] * item["quantity"]
        # BUG: discount is completely ignored
        total += line_total
    return total
