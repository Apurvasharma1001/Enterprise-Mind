import pytest

from app.analysis.chunker import estimate_tokens
from app.retrieval.evidence_pack import (
    LISTED_FACTS,
    PACK_TOKENS,
    EvidenceItem,
    build_evidence_pack,
    put_asked_first,
    shorten_list,
)

PAGE = "/projects/1"


def item(text: str) -> EvidenceItem:
    return EvidenceItem(text, PAGE)


def item_of(tokens: int, name: str) -> EvidenceItem:
    """An item that takes up about this many tokens of the pack."""
    text = name
    while estimate_tokens(text) < tokens:
        text += " refund"
    return item(text)


def test_items_are_numbered_in_the_order_of_their_groups() -> None:
    people = [item("Two people"), item("Vikram"), item("Priya")]
    technologies = [item("FastAPI")]

    pack = build_evidence_pack([people, [], technologies])

    assert pack == {
        "E1": item("Two people"),
        "E2": item("Vikram"),
        "E3": item("Priya"),
        "E4": item("FastAPI"),
    }


def test_fact_that_two_topics_need_is_numbered_once_and_takes_room_once() -> None:
    needed_twice, other = item_of(PACK_TOKENS // 3, "status"), item_of(PACK_TOKENS // 2, "people")

    pack = build_evidence_pack([[needed_twice, other], [needed_twice]])

    assert list(pack.values()) == [needed_twice, other]


def test_long_group_does_not_push_out_another_group() -> None:
    # Three items of this size fit.
    passages = [item_of(PACK_TOKENS // 4, f"passage {number}") for number in range(5)]
    people = item_of(PACK_TOKENS // 4, "people")

    pack = build_evidence_pack([passages, [people]])

    assert list(pack.values()) == [*passages[:2], people]


def test_item_that_does_not_fit_leaves_its_room_to_a_shorter_one() -> None:
    first, too_long = item_of(PACK_TOKENS // 2, "first"), item_of(PACK_TOKENS, "too long")

    pack = build_evidence_pack([[first, too_long, item("short")]])

    assert list(pack.values()) == [first, item("short")]


def test_no_evidence_gives_an_empty_pack() -> None:
    assert build_evidence_pack([]) == {}
    assert build_evidence_pack([[], []]) == {}


@pytest.mark.parametrize(
    ("question", "in_order"),
    [
        ("Has Dudley Lee committed?", ["Dudley Lee", "Dudley Moore", "Ada Lovelace", "Mike Lam"]),
        ("What did dudley write?", ["Dudley Moore", "Dudley Lee", "Ada Lovelace", "Mike Lam"]),
        ("Who works on our project?", ["Ada Lovelace", "Mike Lam", "Dudley Moore", "Dudley Lee"]),
    ],
    ids=["whole name", "part of a name", "no name"],
)
def test_names_in_the_question_come_first_and_the_others_keep_their_order(
    question: str, in_order: list[str]
) -> None:
    names = ["Ada Lovelace", "Mike Lam", "Dudley Moore", "Dudley Lee"]

    assert put_asked_first(names, question, str) == in_order


def test_words_that_say_little_move_no_name() -> None:
    names = ["Ada Lovelace", "The Project", "J. de Boer"]

    assert put_asked_first(names, "Is de J in the project?", str) == names


def test_long_list_is_cut_and_says_so() -> None:
    entries = [item(f"Person {number}") for number in range(LISTED_FACTS + 1)]

    whole = shorten_list(item("15 people."), entries[:LISTED_FACTS])
    cut = shorten_list(item("16 people."), entries)

    assert whole == [item("15 people."), *entries[:LISTED_FACTS]]
    assert cut == [
        item("16 people. Only some of them are listed here."),
        *entries[:LISTED_FACTS],
    ]
