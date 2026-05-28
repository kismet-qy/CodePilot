"""Tests for pagination."""

from pagination import paginate


def test_paginate_page_1() -> None:
    items = [1, 2, 3, 4, 5]
    assert paginate(items, page=1, page_size=2) == [1, 2]


def test_paginate_page_2() -> None:
    items = [1, 2, 3, 4, 5]
    assert paginate(items, page=2, page_size=2) == [3, 4]


def test_paginate_page_3() -> None:
    items = [1, 2, 3, 4, 5]
    assert paginate(items, page=3, page_size=2) == [5]


def test_paginate_empty() -> None:
    items = []
    assert paginate(items, page=1, page_size=2) == []
