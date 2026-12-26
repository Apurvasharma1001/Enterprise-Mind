"""The Verification Agent: check a statement against its sources before it is shown (D-62)."""

import re

from app.agents.state import CheckedStatement, Statement, Verdict
from app.agents.status_sentences import ESTIMATE_NOTE
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_names import has_name, split_words

# A number, a version such as 2.17.1 or a date such as 2026-07-09, each as a whole.
NUMBER = re.compile(r"\d+(?:[.:/-]\d+)*")
NUMBER_WORDS = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
}
# A name is one or more words with a capital letter, such as ML Pipeline.
CAPITAL_WORD = r"[^\W_]*[A-Z][^\W_]*"
NAME = re.compile(rf"{CAPITAL_WORD}(?:[ -]{CAPITAL_WORD})*")
# This capital letter does not make a word a name.
SENTENCE_START = re.compile(r"(?:^|[.!?] )[A-Z]")
# Facts name people and nothing more, so one of these is a guess of the model.
PRONOUNS = {"he", "she", "him", "her", "his", "hers"}
# How many sources of a statement take its place when the check fails.
QUOTED_SOURCES = 5


def check_statement(
    statement: Statement, evidence: dict[str, EvidenceItem], question: str
) -> CheckedStatement:
    """Let a statement through that its sources show, or else let the sources speak themselves.

    A statement without a source only says that something is missing, so nothing is shown for it.
    """
    sources = [number for number in dict.fromkeys(statement.sources) if number in evidence]
    if not sources:
        return CheckedStatement(written=statement, verdict=Verdict.NO_SOURCE, shown=[])
    sentence = statement.sentence
    sources = add_closest_item(sentence, sources, evidence)
    sources_text = " ".join(evidence[number].text for number in sources)
    evidence_text = " ".join(item.text for item in evidence.values())
    if is_shown(sentence, sources_text) and are_names_known(
        sentence, question, sources_text, evidence_text
    ):
        shown = [Statement(sentence=sentence, sources=sources)]
        return CheckedStatement(written=statement, verdict=Verdict.CONFIRMED, shown=shown)
    shown = [quote_item(number, evidence[number]) for number in sources[:QUOTED_SOURCES]]
    return CheckedStatement(written=statement, verdict=Verdict.REPLACED, shown=shown)


def add_closest_item(
    sentence: str, sources: list[str], evidence: dict[str, EvidenceItem]
) -> list[str]:
    """Put the item that shares the most words with a sentence before its sources, if it is none.

    Of a long document, the model sometimes names the piece next to the one that it has read.
    """
    words = set(split_words(sentence))
    # The sources come first, because of several equal items max() returns the first.
    closest = max(
        [*sources, *evidence],
        key=lambda number: len(words.intersection(split_words(evidence[number].text))),
    )
    return sources if closest in sources else [closest, *sources]


def is_shown(sentence: str, sources_text: str) -> bool:
    """Say whether its numbers and pronouns come from the sources, and an estimate is called one."""
    hides_estimate = (
        "%" in sentence and ESTIMATE_NOTE in sources_text and "estimate" not in sentence.lower()
    )
    guesses_pronoun = PRONOUNS.intersection(split_words(sentence)) - set(split_words(sources_text))
    return (
        not hides_estimate
        and not guesses_pronoun
        and find_numbers(sentence) <= find_numbers(sources_text)
    )


def are_names_known(sentence: str, question: str, sources_text: str, evidence_text: str) -> bool:
    """Say whether the evidence has every name in a sentence.

    A question can name a project that the user may not see, and the model sometimes answers as if
    it knew that project. So a name from the question has to be in the sentence's own sources.
    """
    return all(
        has_name(sources_text if has_name(question, name) else evidence_text, name)
        for name in find_names(sentence)
    )


def find_numbers(text: str) -> set[str]:
    """Collect the numbers, versions and dates of a text. "Two" counts as 2."""
    written_out = {NUMBER_WORDS[word] for word in split_words(text) if word in NUMBER_WORDS}
    return written_out.union(NUMBER.findall(text))


def find_names(sentence: str) -> list[str]:
    """Collect the names in a sentence by their capital letters."""
    return NAME.findall(SENTENCE_START.sub(lambda start: start.group().lower(), sentence))


def quote_item(number: str, item: EvidenceItem) -> Statement:
    """Let the evidence speak for itself: a fact in its own words, of a file only the place."""
    return Statement(sentence=f"See {item.place}." if item.place else item.text, sources=[number])
