"""Choose and number the evidence that the language model gets for a question (SRS 3.4, D-61)."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from itertools import zip_longest

from app.analysis.chunker import estimate_tokens
from app.retrieval.project_names import GENERAL_WORDS, split_words

# By the estimate that also cuts the chunks. If the project is known, a chunk that answers the
# question fits into this many tokens for all 136 questions of D-56.
PACK_TOKENS = 3000
# How many entries of a long list, such as the authors of a large project, the model gets.
LISTED_FACTS = 15


@dataclass(frozen=True)
class EvidenceItem:
    """A fact in full sentences, or a piece of a file, with the page that shows it."""

    text: str
    # An address on GitHub, or the path of the project's page here.
    url: str
    # Where a piece of a file is from, such as "app/login.py lines 20 to 34 of Auth Service".
    place: str | None = None


def put_asked_first[Fact](
    facts: Iterable[Fact], question: str, name_fact: Callable[[Fact], str]
) -> list[Fact]:
    """Put the facts first whose names share the most words with the question.

    All others keep their order. So a list can be cut without losing what the question names.
    """
    # Shorter words are mostly no names, and an initial says too little.
    asked = {word for word in split_words(question) if len(word) > 2} - GENERAL_WORDS
    return sorted(facts, key=lambda fact: -len(asked.intersection(split_words(name_fact(fact)))))


def shorten_list(total: EvidenceItem, entries: list[EvidenceItem]) -> list[EvidenceItem]:
    """Keep the first entries of a list, after the item that says how many there are."""
    if len(entries) > LISTED_FACTS:
        total = replace(total, text=f"{total.text} Only some of them are listed here.")
    return [total, *entries[:LISTED_FACTS]]


def build_evidence_pack(groups: list[list[EvidenceItem]]) -> dict[str, EvidenceItem]:
    """Number the items that fit into PACK_TOKENS, for an answer to cite: E1, E2 and so on.

    The groups take turns with their next item, so a long group cannot push out another one.
    """
    packed: set[EvidenceItem] = set()
    free_tokens = PACK_TOKENS
    for turn in zip_longest(*groups):
        for item in turn:
            if item is None or item in packed:
                continue
            tokens = estimate_tokens(item.text)
            if tokens <= free_tokens:
                packed.add(item)
                free_tokens -= tokens
    in_order = dict.fromkeys(item for group in groups for item in group if item in packed)
    return {f"E{number}": item for number, item in enumerate(in_order, start=1)}
