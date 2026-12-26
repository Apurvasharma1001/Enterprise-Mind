from app.agents.state import Statement
from scripts.ask_as_user import describe_statement

ACTIVE = Statement(sentence="It is active.", sources=["E3", "E1"])
FIXED_REPLY = Statement(sentence="I found no direct answer to this.", sources=[])


def test_statement_names_its_sources_behind_the_sentence() -> None:
    assert describe_statement(ACTIVE) == "It is active. [E3, E1]"
    assert describe_statement(FIXED_REPLY) == "I found no direct answer to this."
