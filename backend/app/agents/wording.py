"""Small pieces of the sentences in which the agents write down facts."""

from collections.abc import Sequence

# How many names one sentence holds, such as the libraries in a manifest.
NAMES_PER_SENTENCE = 25


def count_of(number: int, noun: str, plural: str | None = None) -> str:
    """Write a number with its noun: "1 commit" or "3 commits"."""
    return f"{number} {noun}" if number == 1 else f"{number} {plural or f'{noun}s'}"


def join_names(names: Sequence[str]) -> str:
    """Join names as in a sentence: "a, b and c"."""
    *first_names, last_name = names
    return f"{', '.join(first_names)} and {last_name}" if first_names else last_name


def join_first_names(names: Sequence[str], most: int = NAMES_PER_SENTENCE) -> str:
    """Join names as in a sentence, but only count those after the first: "a, b and 3 more"."""
    rest = len(names) - most
    return join_names([*names[:most], f"{rest} more"] if rest > 0 else names)


def count_and_name(
    names: Sequence[str], noun: str, plural: str, most: int = NAMES_PER_SENTENCE
) -> str:
    """Count things and name the first ones: "2 datasets (a and b)" or "no dataset"."""
    if not names:
        return f"no {noun}"
    return f"{count_of(len(names), noun, plural)} ({join_first_names(names, most)})"
