from app.retrieval.evidence_pack import EvidenceItem
from scripts.show_evidence import describe_items


def test_facts_are_shown_whole_and_of_a_piece_of_a_file_only_the_place() -> None:
    login = "https://github.com/technova/auth-service/blob/4f2/app/login.py?plain=1#L20-L34"
    place = "app/login.py lines 20 to 34 of Auth Service"
    evidence = {
        "E1": EvidenceItem("Auth Service is active.", "/projects/5"),
        "E2": EvidenceItem(f"From {place}:\ndef log_in(", login, place),
    }

    assert describe_items(evidence) == [
        "E1. Auth Service is active.",
        "    /projects/5",
        "E2. app/login.py lines 20 to 34 of Auth Service",
        f"    {login}",
    ]
