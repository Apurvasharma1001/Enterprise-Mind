from app.agents.answer import Answer, TraceStep
from app.agents.planner import Plan, Topic
from app.agents.state import CheckedStatement, Statement, Verdict
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_names import FoundProject

ACTIVE = Statement(sentence="It is active.", sources=["E3", "E1"])
FIXED_REPLY = Statement(sentence="I found nothing about the rest of the question.", sources=[])
EVIDENCE = {
    "E1": EvidenceItem("Web Shop is active.", "/projects/7"),
    "E2": EvidenceItem("Web Shop has 0 open issues.", "/projects/7"),
    "E3": EvidenceItem("From README.md:\n# Web Shop", "https://github.com/x", "README.md line 1"),
}


def test_sources_are_only_the_evidence_that_the_statements_name() -> None:
    answer = Answer("Is it active?")
    answer.evidence = EVIDENCE
    answer.statements = [ACTIVE, FIXED_REPLY]

    assert list(answer.sources) == ["E1", "E3"]


def test_step_can_be_stored_as_json_with_everything_that_it_added() -> None:
    plan = Plan(topics=[Topic.STATUS], project="shop", language=None, folder=None, search=None)
    project = FoundProject(7, "Web Shop", "Platform", "Web Shop", ["technova/shop"])
    check = CheckedStatement(written=ACTIVE, verdict=Verdict.CONFIRMED, shown=[ACTIVE])
    result = {"plan": plan, "projects": [project], "evidence": EVIDENCE, "checks": [check]}

    stored = TraceStep(name="planner", started_ms=3, duration_ms=540, result=result).model_dump(
        mode="json"
    )

    assert stored["result"]["plan"]["topics"] == ["status"]
    assert stored["result"]["projects"][0]["team_name"] == "Platform"
    assert stored["result"]["evidence"]["E3"]["place"] == "README.md line 1"
    assert stored["result"]["checks"][0]["verdict"] == "confirmed"
