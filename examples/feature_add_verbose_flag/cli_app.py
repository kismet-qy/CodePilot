"""CLI application - needs verbose flag feature."""

import argparse


def main():
    parser = argparse.ArgumentParser(description="Sample CLI app")
    parser.add_argument("--name", default="World", help="Name to greet")
    # TODO: Add --verbose flag
    args = parser.parse_args()

    greeting = f"Hello, {args.name}!"
    print(greeting)

    # Feature to add: when --verbose, also print timestamp and args


if __name__ == "__main__":
    main()
