"""Small pieces of the sentences in which the agents write down facts."""

from collections.abc import Sequence


def count_of(number: int, noun: str, plural: str | None = None) -> str:
    """Write a number with its noun: "1 commit" or "3 commits"."""
    return f"{number} {noun}" if number == 1 else f"{number} {plural or f'{noun}s'}"


def join_names(names: Sequence[str]) -> str:
    """Join names as in a sentence: "a, b and c"."""
    *first_names, last_name = names
    return f"{', '.join(first_names)} and {last_name}" if first_names else last_name
