"""Print the facts of a project that a demo person may see (FR-32 to FR-37, D-57).

Run from the backend folder, with PostgreSQL running:
    uv run python -m scripts.show_project_facts rohan.das@technova.test "auth service"
    uv run python -m scripts.show_project_facts ananya.gupta@technova.test ml-pipeline \\
        --language Python
"""

import argparse
import asyncio
from collections import Counter
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, resolve_access_scope
from app.config import Settings
from app.db.session import create_database_engine, create_session_factory
from app.retrieval.evidence import Evidence
from app.retrieval.project_estimates import SignalName, estimate_completion, judge_activity
from app.retrieval.project_facts import (
    DatasetFact,
    FileFact,
    MilestoneFact,
    PersonFact,
    ProjectState,
    RepositoryFact,
    TechnologyFact,
    list_datasets,
    list_files,
    list_people,
    list_technologies,
    read_project_state,
)
from app.retrieval.project_names import FoundProject, find_projects
from scripts.seed_demo_projects import SeedNotApplicable, find_person

SHOWN_PEOPLE = 10
# Their percentage was typed by the project's people, so it has no counts behind it.
DECLARED_SIGNALS = (SignalName.DECLARED_PROGRESS, SignalName.DECLARED_COMPLETED)


def describe_status(state: ProjectState, now: datetime) -> list[str]:
    declared_status = state.declared_status.replace("_", " ")
    lines = [f"Status: {judge_activity(state, now)}, declared {declared_status}"]
    lines += [describe_repository(fact, now) for fact in state.repositories]
    lines += [describe_milestone(fact, now) for fact in state.milestones if fact.is_open]
    return lines


def describe_repository(fact: RepositoryFact, now: datetime) -> str:
    if fact.last_synced_at is None:
        return f"{fact.repository_name}: not synced yet"
    details = [f"last sync {fact.last_synced_at:%Y-%m-%d}", f"open issues: {fact.open_issues}"]
    if fact.pushed_at:
        details.insert(0, f"last push {fact.pushed_at:%Y-%m-%d}")
    if fact.last_commit_at:
        days = (now - fact.last_commit_at).days
        details.insert(0, f"last commit {fact.last_commit_at:%Y-%m-%d} ({days} days ago)")
    if fact.latest_release:
        details.append(f"latest release {fact.latest_release}")
    if fact.is_archived:
        details.append("archived")
    return f"{fact.repository_name}: {', '.join(details)}"


def describe_milestone(fact: MilestoneFact, now: datetime) -> str:
    details = [f"open issues: {fact.open_issues}", f"closed issues: {fact.closed_issues}"]
    if fact.due_on:
        due = "overdue since" if fact.due_on.date() < now.date() else "due"
        details.append(f"{due} {fact.due_on:%Y-%m-%d}")
    return f"open milestone {fact.title}: {', '.join(details)}"


def describe_completion(state: ProjectState) -> list[str]:
    estimate = estimate_completion(state)
    if estimate.percentage_range is None:
        lines = ["Completion: no estimate, the signals say too little"]
    else:
        lowest, highest = estimate.percentage_range
        percentages = f"{lowest}%" if lowest == highest else f"{lowest} to {highest}%"
        lines = [f"Completion: {percentages}, an estimate from these signals"]
    for signal in estimate.signals:
        counts = "" if signal.name in DECLARED_SIGNALS else f"{signal.done} of {signal.total}, "
        lines.append(f"{signal.name}: {counts}{signal.percentage}%")
    for item in state.checklist_items:
        if not item.is_done:
            lines.append(f"not done: {item.text}, {describe_evidence(item.evidence)}")
    return lines


def describe_people(people: list[PersonFact]) -> list[str]:
    lines = [f"People: {len(people)}", *map(describe_person, people[:SHOWN_PEOPLE])]
    if len(people) > SHOWN_PEOPLE:
        lines.append(f"and {len(people) - SHOWN_PEOPLE} more")
    return lines


def describe_person(person: PersonFact) -> str:
    name = person.name
    if person.role:
        position = person.role.replace("_", " ")
        name += f" ({position}, {person.team_name})" if person.team_name else f" ({position})"
    kind = "declared member" if person.is_declared_member else "contributor"
    details = [kind, f"commits: {person.commit_count}"]
    if person.last_commit_at:
        details.append(f"last commit {person.last_commit_at:%Y-%m-%d}")
    return f"{name}: {', '.join(details)}"


def describe_technologies(technologies: list[TechnologyFact]) -> list[str]:
    names_of_evidence: dict[Evidence, list[str]] = {}
    for fact in technologies:
        name = f"{fact.name} {fact.version}" if fact.version else fact.name
        names_of_evidence.setdefault(fact.evidence, []).append(name)
    lines = [f"Technologies: {len({fact.name for fact in technologies})}"]
    for evidence, names in names_of_evidence.items():
        lines.append(f"{', '.join(names)}: {describe_evidence(evidence)}")
    return lines


def describe_datasets(datasets: list[DatasetFact]) -> list[str]:
    lines = [f"Datasets: {len({(fact.name, fact.kind) for fact in datasets})}"]
    return lines + [
        f"{fact.name} ({fact.kind.replace('_', ' ')}): {describe_evidence(fact.evidence)}"
        for fact in datasets
    ]


def describe_files(files: list[FileFact], lists_them: bool) -> list[str]:
    if lists_them:
        return [f"Files: {len(files)}", *(describe_evidence(fact.evidence) for fact in files)]
    languages = Counter(fact.language or "no known language" for fact in files)
    return [
        f"Files: {len(files)}",
        *(f"{language}: {count}" for language, count in languages.most_common()),
    ]


def describe_evidence(evidence: Evidence) -> str:
    """Name what shows a fact, with its address on GitHub."""
    if evidence.path is None:
        return f"GitHub's language statistics, {evidence.url}"
    line = f" line {evidence.line}" if evidence.line is not None else ""
    return f"{evidence.path}{line}, {evidence.url}"


async def describe_project(
    session: AsyncSession,
    scope: AccessScope,
    project: FoundProject,
    language: str | None,
    folder: str | None,
) -> list[list[str]]:
    """Describe a project in sections, each with a first line that sums it up."""
    project_id = project.project_id
    sections = [[f"{project.project_name}, team {project.team_name}"]]
    if state := await read_project_state(session, scope, project_id):
        sections += [describe_status(state, datetime.now(UTC)), describe_completion(state)]
    files = await list_files(session, scope, project_id, language, folder)
    return [
        *sections,
        describe_people(await list_people(session, scope, project_id)),
        describe_technologies(await list_technologies(session, scope, project_id)),
        describe_datasets(await list_datasets(session, scope, project_id)),
        describe_files(files, lists_them=bool(language or folder)),
    ]


async def show_facts(
    settings: Settings, email: str, name: str, language: str | None, folder: str | None
) -> None:
    engine = create_database_engine(settings)
    try:
        async with create_session_factory(engine)() as session:
            scope = await resolve_access_scope(session, await find_person(session, email))
            projects = await find_projects(session, scope, name)
            if not projects:
                print(f'No project called "{name}" within the access scope of {email}')
            for project in projects:
                for section in await describe_project(session, scope, project, language, folder):
                    print("\n  ".join(section))
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a project's facts as a person sees them.")
    parser.add_argument("email", help="for example rohan.das@technova.test")
    parser.add_argument("project", help="the name of a project or of one of its repositories")
    parser.add_argument("--language", help="list the files in this language, such as Python")
    parser.add_argument("--folder", help="list the files in folders of this name, such as tests")
    arguments = parser.parse_args()
    try:
        asyncio.run(
            show_facts(
                Settings(),
                arguments.email,
                arguments.project,
                arguments.language,
                arguments.folder,
            )
        )
    except (SeedNotApplicable, OSError) as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
