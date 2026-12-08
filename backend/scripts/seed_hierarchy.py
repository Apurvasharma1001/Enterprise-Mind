"""Load the organization hierarchy from a TOML seed file into an empty database.

Run from the backend folder: uv run python -m scripts.seed_hierarchy ../data/seed/hierarchy.toml
"""

import argparse
import asyncio
import tomllib
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.field_types import CommitEmails, Email, GitHubUsername, Name
from app.config import Settings
from app.db.models import Department, Organization, Role, Team, User, UserCommitIdentity
from app.db.session import create_database_engine, create_session_factory


class SeedFileInvalid(Exception):
    """The seed file cannot be read or breaks a rule; the message lists every problem."""


class DatabaseNotEmpty(Exception):
    """An organization exists already, and the seed must not mix with existing data."""


class SeedModel(BaseModel):
    # A misspelled key, such as "fullname", is reported instead of being ignored.
    model_config = ConfigDict(extra="forbid")


class PersonSeed(SeedModel):
    full_name: Name
    email: Email
    github_username: GitHubUsername | None = None
    commit_emails: CommitEmails = []


class TeamSeed(SeedModel):
    name: Name
    supervisor: Email
    members: list[PersonSeed]


class DepartmentSeed(SeedModel):
    name: Name
    head: PersonSeed
    supervisors: list[PersonSeed]
    teams: list[TeamSeed]


class OrganizationSeed(SeedModel):
    name: Name
    manager: PersonSeed


class HierarchySeed(SeedModel):
    organization: OrganizationSeed
    departments: list[DepartmentSeed]


def read_hierarchy(seed_file: Path) -> HierarchySeed:
    """Parse and check the seed file, raising SeedFileInvalid with every problem found."""
    try:
        content = tomllib.loads(seed_file.read_text(encoding="utf-8"))
        hierarchy = HierarchySeed.model_validate(content)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise SeedFileInvalid(str(error)) from error
    problems = find_problems(hierarchy)
    if problems:
        raise SeedFileInvalid("\n".join(problems))
    return hierarchy


def find_problems(hierarchy: HierarchySeed) -> list[str]:
    """Find problems that involve several entries, such as a duplicate email address."""
    people = list_people(hierarchy)
    github_usernames = [person.github_username for person in people if person.github_username]
    commit_emails = [email for person in people for email in person.commit_emails]
    problems = [
        *report_duplicates("email", [person.email for person in people]),
        *report_duplicates("GitHub username", github_usernames),
        *report_duplicates("commit email", commit_emails),
        *report_sign_in_emails_of_others(people),
        *report_duplicates("department", [department.name for department in hierarchy.departments]),
    ]
    for department in hierarchy.departments:
        team_names = [team.name for team in department.teams]
        problems += report_duplicates(f"team in {department.name}", team_names)
        # A supervisor's teams must all be in one department (SRS 2.3), so a team may only name
        # a supervisor listed under its own department.
        supervisor_emails = {supervisor.email for supervisor in department.supervisors}
        problems += [
            f"team {team.name} in {department.name}: {team.supervisor} is not a supervisor there"
            for team in department.teams
            if team.supervisor not in supervisor_emails
        ]
    return problems


def report_duplicates(label: str, values: list[str]) -> list[str]:
    return [f"duplicate {label}: {value}" for value, count in Counter(values).items() if count > 1]


def report_sign_in_emails_of_others(people: list[PersonSeed]) -> list[str]:
    # The rule PATCH /api/me applies: a sign-in email belongs to its owner.
    sign_in_emails = {person.email for person in people}
    return [
        f"commit email {email} of {person.email} is another person's sign-in email"
        for person in people
        for email in person.commit_emails
        if email in sign_in_emails and email != person.email
    ]


def list_people(hierarchy: HierarchySeed) -> list[PersonSeed]:
    people = [hierarchy.organization.manager]
    for department in hierarchy.departments:
        people.append(department.head)
        people.extend(department.supervisors)
        for team in department.teams:
            people.extend(team.members)
    return people


async def insert_hierarchy(session: AsyncSession, hierarchy: HierarchySeed) -> None:
    """Insert the whole hierarchy; the caller's transaction makes it all or nothing."""
    if await session.scalar(select(Organization.id).limit(1)) is not None:
        raise DatabaseNotEmpty(
            "an organization exists already; load the seed into an empty database"
        )
    organization = Organization(name=hierarchy.organization.name)
    session.add(organization)
    await session.flush()
    session.add(build_user(hierarchy.organization.manager, Role.ORG_MANAGER))
    for department_seed in hierarchy.departments:
        await insert_department(session, organization.id, department_seed)
    await session.flush()
    await insert_commit_emails(session, list_people(hierarchy))


async def insert_department(
    session: AsyncSession, organization_id: int, department_seed: DepartmentSeed
) -> None:
    department = Department(organization_id=organization_id, name=department_seed.name)
    session.add(department)
    await session.flush()
    head = build_user(department_seed.head, Role.DEPARTMENT_HEAD, department_id=department.id)
    session.add(head)
    supervisors = {
        person.email: build_user(person, Role.SUPERVISOR, department_id=department.id)
        for person in department_seed.supervisors
    }
    session.add_all(supervisors.values())
    # Each flush sends the pending rows to the database, which gives them their ids.
    await session.flush()
    for team_seed in department_seed.teams:
        supervisor_id = supervisors[team_seed.supervisor].id
        team = Team(department_id=department.id, name=team_seed.name, supervisor_id=supervisor_id)
        session.add(team)
        await session.flush()
        session.add_all(
            build_user(person, Role.MEMBER, team_id=team.id) for person in team_seed.members
        )


async def insert_commit_emails(session: AsyncSession, people: list[PersonSeed]) -> None:
    # Every person was inserted by now, so each has an id to link their addresses to.
    rows = await session.execute(select(User.email, User.id))
    user_ids = {email: user_id for email, user_id in rows}
    session.add_all(
        UserCommitIdentity(email=email, user_id=user_ids[person.email])
        for person in people
        for email in person.commit_emails
    )
    await session.flush()


def build_user(
    person: PersonSeed, role: Role, *, team_id: int | None = None, department_id: int | None = None
) -> User:
    return User(
        email=person.email,
        full_name=person.full_name,
        github_username=person.github_username,
        role=role,
        team_id=team_id,
        department_id=department_id,
    )


async def load_seed_file(seed_file: Path) -> HierarchySeed:
    hierarchy = read_hierarchy(seed_file)
    engine = create_database_engine(Settings())
    try:
        async with create_session_factory(engine).begin() as session:
            await insert_hierarchy(session, hierarchy)
    finally:
        await engine.dispose()
    return hierarchy


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Load the organization hierarchy into an empty database."
    )
    parser.add_argument("seed_file", type=Path, help="for example ../data/seed/hierarchy.toml")
    arguments = parser.parse_args()
    try:
        hierarchy = asyncio.run(load_seed_file(arguments.seed_file))
    except (SeedFileInvalid, DatabaseNotEmpty) as error:
        raise SystemExit(f"Seed not loaded:\n{error}") from None
    team_count = sum(len(department.teams) for department in hierarchy.departments)
    print(
        f"Loaded {hierarchy.organization.name}: {len(hierarchy.departments)} departments, "
        f"{team_count} teams, {len(list_people(hierarchy))} users."
    )


if __name__ == "__main__":
    main()
