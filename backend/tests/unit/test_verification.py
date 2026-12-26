import pytest

from app.agents.state import Statement, Verdict
from app.agents.status_sentences import ESTIMATE_NOTE
from app.agents.verification import check_statement
from app.retrieval.evidence_pack import EvidenceItem

EVIDENCE = {
    "E1": EvidenceItem("Web Shop has closed 4 of its 6 issues.", "/projects/7"),
    "E2": EvidenceItem(
        "Web Shop was last updated on 2026-07-09, 170 days ago, and one milestone is open.",
        "/projects/7",
    ),
    "E3": EvidenceItem(
        "From docs/usage.md lines 3 to 9 of Web Shop:\nIt needs Redis 7.4.12 and listens on 8000.",
        "https://github.com/technova/shop/blob/4f2/docs/usage.md",
        "docs/usage.md lines 3 to 9 of Web Shop",
    ),
    "E4": EvidenceItem(f"Web Shop is 50 to 67% complete. {ESTIMATE_NOTE}", "/projects/7"),
    "E5": EvidenceItem(
        "From README.md lines 1 to 4 of Web Shop:\nThe Till Service reads the orders. A clerk"
        " logs in with his card.",
        "https://github.com/technova/shop/blob/4f2/README.md",
        "README.md lines 1 to 4 of Web Shop",
    ),
    "E6": EvidenceItem("The people of Web Shop declare that 80% of it is done.", "/projects/7"),
}
QUESTION = "How far are Web Shop and the till service?"


def check(sentence: str, *sources: str) -> list[Statement]:
    statement = Statement(sentence=sentence, sources=list(sources))
    return check_statement(statement, EVIDENCE, QUESTION).shown


@pytest.mark.parametrize(
    ("sentence", "source"),
    [
        ("Web Shop has closed four of its 6 issues.", "E1"),
        ("Web Shop was last updated on 2026-07-09 and has 1 open milestone.", "E2"),
        ("Web Shop needs Redis 7.4.12.", "E3"),
        ("Web Shop is estimated to be 50 to 67% complete.", "E4"),
        ("The people of Web Shop declare 80% of it as done.", "E6"),
        ("Yes, Web Shop is active. There is an open milestone.", "E2"),
        ("Web Shop has closed 4 of its 6 issues and uses Redis.", "E1"),
        ("A clerk logs in with his card.", "E5"),
    ],
)
def test_statement_with_the_numbers_and_names_of_the_evidence_is_shown_as_it_is(
    sentence: str, source: str
) -> None:
    assert check(sentence, source) == [Statement(sentence=sentence, sources=[source])]


@pytest.mark.parametrize(
    ("sentence", "source"),
    [
        ("Web Shop has closed five of its 6 issues.", "E1"),
        ("Web Shop has closed 67% of its 6 issues.", "E1"),
        ("Web Shop was last updated on 2026-07-08.", "E2"),
        ("Web Shop was last updated on 2026-07.", "E2"),
        ("Web Shop has closed 4 of its 6 issues, like Data Hub.", "E1"),
        ("Its author has closed 4 of his 6 issues.", "E1"),
        # The question names it, and only another source than the statement's own does too.
        ("The Till Service has closed 4 of its 6 issues.", "E1"),
    ],
)
def test_statement_with_something_else_than_its_source_gives_way_to_the_words_of_it(
    sentence: str, source: str
) -> None:
    assert check(sentence, source) == [Statement(sentence=EVIDENCE[source].text, sources=[source])]


def test_piece_of_a_file_is_named_by_its_place_and_not_quoted() -> None:
    assert check("Web Shop needs Redis 7.4.11.", "E3") == [
        Statement(sentence="See docs/usage.md lines 3 to 9 of Web Shop.", sources=["E3"])
    ]


def test_words_of_a_name_have_to_stand_together() -> None:
    assert check("The Web Service reads the orders.", "E5") == [
        Statement(sentence="See README.md lines 1 to 4 of Web Shop.", sources=["E5"])
    ]


def test_estimate_has_to_be_called_one() -> None:
    [quoted] = check("Web Shop is 50 to 67% complete.", "E4")

    assert quoted.sentence.endswith(ESTIMATE_NOTE)


def test_statement_without_a_known_source_is_left_out() -> None:
    assert check("It is not known who pays for Web Shop.", "none") == []
    assert check("Web Shop is active.", "E9") == []
    assert check("Web Shop has closed 4 issues.", "none", "E1") == [
        Statement(sentence="Web Shop has closed 4 issues.", sources=["E1"])
    ]


@pytest.mark.parametrize(
    ("sentence", "source", "verdict"),
    [
        ("Web Shop has closed 4 of its 6 issues.", "E1", Verdict.CONFIRMED),
        ("Web Shop has closed 5 of its 6 issues.", "E1", Verdict.REPLACED),
        ("It is not known who pays for Web Shop.", "none", Verdict.NO_SOURCE),
    ],
)
def test_check_keeps_what_the_model_wrote_and_says_what_it_decided(
    sentence: str, source: str, verdict: Verdict
) -> None:
    written = Statement(sentence=sentence, sources=[source])

    checked = check_statement(written, EVIDENCE, QUESTION)

    assert (checked.written, checked.verdict) == (written, verdict)


def test_item_that_is_closest_to_a_statement_is_added_to_its_sources() -> None:
    sentence = "Web Shop needs Redis 7.4.12 and listens on 8000."

    assert check(sentence, "E1", "E1") == [Statement(sentence=sentence, sources=["E3", "E1"])]


def test_sources_stay_as_they_are_when_no_other_item_is_closer() -> None:
    assert check("Web Shop is active.", "E4", "E1") == [
        Statement(sentence="Web Shop is active.", sources=["E4", "E1"])
    ]


def test_statement_about_a_long_list_gives_way_to_the_first_of_its_sources_only() -> None:
    evidence = {f"E{n}": EvidenceItem(f"Author {n} has a commit.", "/") for n in range(1, 17)}
    statement = Statement(sentence="There are 99 authors.", sources=list(evidence))

    shown = check_statement(statement, evidence, QUESTION).shown

    assert [quoted.sources for quoted in shown] == [
        ["E1"],
        ["E2"],
        ["E3"],
        ["E4"],
        ["E5"],
    ]
