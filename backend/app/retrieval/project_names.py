"""Find the projects that a name or a question means, among those the user may see (D-60)."""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope
from app.retrieval.project_facts import read_rows
from app.retrieval.sql_templates import PROJECT_NAMES

# How alike two names have to be, from 0 to 1, to differ only by a typing mistake. "Auth Service"
# with one wrong letter is at 0.91; "Auth Service" and "Payment Service" are at 0.72.
TYPING_MISTAKE_LIKENESS = 0.85
# These stand around a name without belonging to it, as in "our auth service repo".
GENERAL_WORDS = {"our", "my", "this", "that", "the", "project", "repository", "repo"}


@dataclass(frozen=True)
class FoundProject:
    project_id: int
    project_name: str
    team_name: str
    # The name, followed by the team if another project in scope has the same one.
    unique_name: str
    # With their owners, such as "octocat/Hello-World".
    repository_names: list[str]


async def find_projects(session: AsyncSession, scope: AccessScope, name: str) -> list[FoundProject]:
    """Find the projects in scope that have this name, or link a repository that has it.

    If none has it, the closest name counts, as long as only a typing mistake lies between them.
    Otherwise a part of a name is enough, such as "petclinic" for spring-petclinic.
    """
    projects = await list_named_projects(session, scope)
    rated = [(rate_likeness(name, project), project) for project in projects]
    highest = max((likeness for likeness, _ in rated), default=0)
    if highest < TYPING_MISTAKE_LIKENESS:
        return [project for project in projects if has_part_of_name(project, name)]
    return [project for likeness, project in rated if likeness == highest]


async def find_projects_in_question(
    session: AsyncSession, scope: AccessScope, question: str
) -> list[FoundProject]:
    """Find the projects in scope whose own name stands in a question.

    Names of repositories do not count, because some are ordinary words, as in pytorch/examples.
    """
    return [
        project
        for project in await list_named_projects(session, scope)
        if has_name(question, project.project_name)
    ]


async def list_named_projects(session: AsyncSession, scope: AccessScope) -> list[FoundProject]:
    """List every project in scope with the names it can be called by."""
    return [FoundProject(**row) for row in await read_rows(session, scope, PROJECT_NAMES)]


def has_name(text: str, name: str) -> bool:
    """Say whether a text has the words of a name one after the other, in any spelling."""
    return f" {' '.join(split_words(name))} " in f" {' '.join(split_words(text))} "


def rate_likeness(name: str, project: FoundProject) -> float:
    """Say how alike a name is to the closest name of a project; 1 means the same."""
    wanted = normalize_name(name)
    # Two full names are alike because of the same owner or team, so these have to be equal.
    full_names = [*project.repository_names, add_team(project.project_name, project.team_name)]
    if wanted in [normalize_name(full_name) for full_name in full_names]:
        return 1
    return max(
        SequenceMatcher(None, wanted, normalize_name(each)).ratio() for each in list_names(project)
    )


def has_part_of_name(project: FoundProject, name: str) -> bool:
    """Say whether one of a project's names has all the words of this one."""
    wanted = set(name_words(name))
    return bool(wanted) and any(wanted.issubset(name_words(each)) for each in list_names(project))


def list_names(project: FoundProject) -> list[str]:
    """List what a project can be called: its name, and its repositories without their owners."""
    return [project.project_name, *(each.partition("/")[2] for each in project.repository_names)]


def add_team(project_name: str, team_name: str) -> str:
    """Name a project with its team, as answers name the projects of other teams."""
    return f"{project_name} of the team {team_name}"


def normalize_name(name: str) -> str:
    """Reduce a name to what tells it apart: "the crop-prediction repo" is "Crop Prediction"."""
    return "".join(name_words(name))


def name_words(name: str) -> list[str]:
    return [word for word in split_words(name) if word not in GENERAL_WORDS]


def split_words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower())
