from app.retrieval.evidence_pack import EvidenceItem
from scripts.show_evidence import describe_pack


def test_facts_are_shown_whole_and_of_a_piece_of_a_file_only_the_place() -> None:
    login = "https://github.com/technova/auth-service/blob/4f2/app/login.py?plain=1#L20-L34"
    pack = {
        "E1": EvidenceItem("Auth Service is active.", "/projects/5"),
        "E2": EvidenceItem("From app/login.py lines 20 to 34 of Auth Service:\ndef log_in(", login),
    }

    assert describe_pack(pack) == [
        "Evidence: 2",
        "E1. Auth Service is active.",
        "    /projects/5",
        "E2. From app/login.py lines 20 to 34 of Auth Service:",
        f"    {login}",
    ]


def test_question_without_evidence_shows_that_there_is_none() -> None:
    assert describe_pack({}) == ["Evidence: 0"]
