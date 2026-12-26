from dataclasses import replace
from datetime import UTC, datetime, timedelta

from app.db.models import ProjectStatus, Role
from app.retrieval.evidence import Evidence
from app.retrieval.project_facts import (
    ChecklistFact,
    MilestoneFact,
    PersonFact,
    ProjectState,
    RepositoryFact,
)
from scripts.show_project_facts import describe_completion, describe_people, describe_status

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
LAST_COMMIT = datetime(2026, 7, 9, tzinfo=UTC)
NAME = "technova/smart-attendance"
STATE = ProjectState(
    project_name="Smart Attendance",
    declared_status=ProjectStatus.IN_PROGRESS,
    declared_progress=80,
    repositories=[RepositoryFact(NAME, False, LAST_COMMIT, NOW, NOW, 3, 5, "v0.2.0", NOW)],
    milestones=[
        MilestoneFact(NAME, "v0.2", False, 0, 5, LAST_COMMIT),
        MilestoneFact(NAME, "v1.0", True, 3, 0, datetime(2026, 8, 31, tzinfo=UTC)),
    ],
    checklist_items=[
        ChecklistFact(
            "Recognize the participants", True, Evidence(NAME, "af9e4a4", "README.md", 82)
        ),
        ChecklistFact("Tell visitors apart", False, Evidence(NAME, "af9e4a4", "README.md", 86)),
    ],
    planned_issues=[],
)


def test_status_gives_the_last_commit_next_to_the_last_push_and_what_is_overdue() -> None:
    assert describe_status(STATE, NOW) == [
        "Status: inactive, declared in progress",
        f"{NAME}: last commit 2026-07-09 (168 days ago), last push 2026-12-24,"
        " last sync 2026-12-24, open issues: 3, latest release v0.2.0",
        "open milestone v1.0: open issues: 3, closed issues: 0, overdue since 2026-08-31",
    ]


def test_milestone_that_is_not_due_yet_is_not_called_overdue() -> None:
    later = replace(STATE.milestones[1], due_on=NOW + timedelta(days=22))
    today = replace(STATE.milestones[1], due_on=NOW - timedelta(hours=4))
    state = replace(STATE, milestones=[later, today])

    due_later, due_today = describe_status(state, NOW)[-2:]

    assert due_later.endswith("closed issues: 0, due 2027-01-15")
    assert due_today.endswith("closed issues: 0, due 2026-12-24")


def test_repository_without_a_sync_shows_no_counts() -> None:
    repository = RepositoryFact(NAME, False, None, None, None, 0, 0, None, None)
    state = replace(STATE, repositories=[repository], milestones=[])

    assert describe_status(state, NOW) == [
        "Status: unknown, declared in progress",
        f"{NAME}: not synced yet",
    ]


def test_completion_is_called_an_estimate_and_shows_its_signals_and_what_is_not_done() -> None:
    assert describe_completion(STATE) == [
        "Completion: 50 to 80%, an estimate from these signals",
        "declared progress: 80%",
        "closed milestones: 1 of 2, 50%",
        "closed issues: 5 of 8, 62%",
        "done items of the README checklist: 1 of 2, 50%",
        "not done: Tell visitors apart, README.md line 86,"
        f" https://github.com/{NAME}/blob/af9e4a4/README.md?plain=1#L86",
    ]


def test_project_that_is_only_declared_completed_shows_no_number_that_somebody_declared() -> None:
    state = replace(
        STATE,
        declared_status=ProjectStatus.COMPLETED,
        declared_progress=None,
        repositories=[],
        milestones=[],
        checklist_items=[],
    )

    assert describe_completion(state) == [
        "Completion: 100%, an estimate from these signals",
        "declared completed: 100%",
    ]


def test_people_are_marked_and_those_not_shown_are_counted() -> None:
    declared = PersonFact("Vikram Singh", Role.MEMBER, "Payments", True, 0, None, [])
    supervisor = PersonFact("Kavya Iyer", Role.SUPERVISOR, None, False, 1, LAST_COMMIT, [NAME])
    others = [PersonFact("Octo Cat", None, None, False, 2, LAST_COMMIT, [NAME])] * 12

    lines = describe_people([declared, supervisor, *others])

    assert lines[:4] == [
        "People: 14",
        "Vikram Singh (member, Payments): declared member, commits: 0",
        "Kavya Iyer (supervisor): contributor, commits: 1, last commit 2026-07-09",
        "Octo Cat: contributor, commits: 2, last commit 2026-07-09",
    ]
    assert lines[-1] == "and 4 more"
