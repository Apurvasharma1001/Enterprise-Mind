from pathlib import Path

import pytest

from app.github.repository_url import parse_repository_url
from scripts.demo_github import DEMO_ORGANIZATION
from scripts.seed_demo_projects import read_projects
from scripts.seed_hierarchy import SeedFileInvalid, read_hierarchy
from tests.demo_stories import DEMO_STORIES

SEED_FOLDER = Path(__file__).resolve().parents[3] / "data" / "seed"
DEMO_PROJECTS_FILE = SEED_FOLDER / "projects.toml"
VALID_PROJECT = """
[[projects]]
team = "Payments"
name = "Payment Service"
description = "Card payments"
declared_status = "in_progress"
members = ["vikram.singh@technova.test"]
repositories = ["https://github.com/octocat/Hello-World"]
"""


def list_linked_repositories() -> list[str]:
    return [
        parse_repository_url(url).full_name.lower()
        for project in read_projects(DEMO_PROJECTS_FILE)
        for url in project.repositories
    ]


def test_demo_projects_link_thirty_different_repositories() -> None:
    repositories = list_linked_repositories()

    assert len(repositories) == 30
    assert len(set(repositories)) == 30


def test_every_demo_story_is_linked() -> None:
    stories = {folder.name for folder in DEMO_STORIES.iterdir() if folder.is_dir()}

    linked = [name.split("/") for name in list_linked_repositories()]
    assert {name for owner, name in linked if owner == DEMO_ORGANIZATION} == stories


def test_demo_project_members_belong_to_the_projects_team() -> None:
    hierarchy = read_hierarchy(SEED_FOLDER / "hierarchy.toml")
    team_emails = {
        team.name: {person.email for person in team.members}
        for department in hierarchy.departments
        for team in department.teams
    }

    for project in read_projects(DEMO_PROJECTS_FILE):
        assert set(project.members) <= team_emails[project.team], project.name


def test_project_without_declared_progress_is_read(tmp_path: Path) -> None:
    seed_file = tmp_path / "projects.toml"
    seed_file.write_text(VALID_PROJECT)

    (project,) = read_projects(seed_file)
    assert project.declared_progress is None


@pytest.mark.parametrize(
    ("valid", "invalid", "reported"),
    [
        ("github.com", "gitlab.com", "GitHub address"),
        ('["vikram.singh@technova.test"]', "[]", "members"),
        ('"in_progress"', '"almost done"', "declared_status"),
        ("description =", "descripton =", "descripton"),
    ],
)
def test_wrong_entry_makes_the_file_invalid(
    tmp_path: Path, valid: str, invalid: str, reported: str
) -> None:
    seed_file = tmp_path / "projects.toml"
    seed_file.write_text(VALID_PROJECT.replace(valid, invalid))

    with pytest.raises(SeedFileInvalid, match=reported):
        read_projects(seed_file)
