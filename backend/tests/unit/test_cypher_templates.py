import pytest

from app.retrieval import cypher_templates

TEMPLATES = {name: value for name, value in vars(cypher_templates).items() if name.isupper()}


@pytest.mark.parametrize("template", TEMPLATES.values(), ids=TEMPLATES.keys())
def test_every_template_keeps_only_teams_in_scope(template: str) -> None:
    assert template.count("(t:Team)") == template.count("t.id IN $team_ids") > 0
