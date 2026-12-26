from app.agents.state import Statement
from app.retrieval.evidence_pack import EvidenceItem
from scripts.ask_as_user import describe_sources, describe_statement

ACTIVE = Statement(sentence="It is active.", sources=["E3", "E1"])
FIXED_REPLY = Statement(sentence="I found no direct answer to this.", sources=[])
EVIDENCE = {
    "E1": EvidenceItem("Web Shop is active.", "/projects/7"),
    "E2": EvidenceItem("Web Shop has 0 open issues.", "/projects/7"),
    "E3": EvidenceItem("From README.md:\n# Web Shop", "https://github.com/x", "README.md line 1"),
}


def test_statement_names_its_sources_behind_the_sentence() -> None:
    assert describe_statement(ACTIVE) == "It is active. [E3, E1]"
    assert describe_statement(FIXED_REPLY) == "I found no direct answer to this."


def test_only_the_evidence_that_the_answer_names_is_listed() -> None:
    assert describe_sources([ACTIVE, FIXED_REPLY], EVIDENCE) == [
        "E1. Web Shop is active.",
        "    /projects/7",
        "E3. README.md line 1",
        "    https://github.com/x",
    ]
    assert describe_sources([FIXED_REPLY], EVIDENCE) == []
