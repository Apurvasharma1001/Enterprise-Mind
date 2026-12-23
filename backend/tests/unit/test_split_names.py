import pytest

from app.knowledge.vector_writer import add_split_names


@pytest.mark.parametrize(
    ("text", "added_words"),
    [
        ("await capturePayment(order)", ["capture Payment"]),
        ("class HTTPServer { parseURL() }", ["HTTP Server", "parse URL"]),
        ("order.shipTo = sha256Hash", ["ship To", "sha256 Hash"]),
    ],
)
def test_words_inside_a_name_are_added_below_the_text(text: str, added_words: list[str]) -> None:
    assert add_split_names(text).split("\n") == [text, *added_words]


@pytest.mark.parametrize(
    "text", ["", "capture_payment(order)", "MAX_LINES = 60", "Read the ISO8583"]
)
def test_text_whose_words_are_already_apart_stays_as_it_is(text: str) -> None:
    assert add_split_names(text) == text
