"""Main application entry point."""

# BUG: Wrong import path - should be utils.helpers
from helpers import format_greeting


def main():
    name = "World"
    return format_greeting(name)


if __name__ == "__main__":
    print(main())
