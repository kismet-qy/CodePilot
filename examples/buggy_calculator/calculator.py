"""Buggy calculator - contains intentional bugs for CodePilot to fix."""


def add(a: float, b: float) -> float:
    return a + b


def subtract(a: float, b: float) -> float:
    return a - b


def multiply(a: float, b: float) -> float:
    return a * b


def divide(a: float, b: float) -> float:
    # BUG: returns a * b instead of a / b
    return a * b
