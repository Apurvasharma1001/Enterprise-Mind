import pytest
from sqlalchemy import text

from app.retrieval import sql_templates

TEMPLATES = {name: value for name, value in vars(sql_templates).items() if name.isupper()}


@pytest.mark.parametrize("template", TEMPLATES.values(), ids=TEMPLATES.keys())
def test_every_template_takes_the_teams_in_scope(template: str) -> None:
    assert "team_ids" in text(template).compile().params
