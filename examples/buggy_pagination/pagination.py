"""Pagination utility - contains intentional bugs for CodePilot to fix."""


def paginate(items: list, page: int, page_size: int) -> list:
    """Return a slice of items for the given page (1-indexed)."""
    # BUG: offset calculated as page * page_size, should be (page - 1) * page_size
    return items[page:page + page_size]
