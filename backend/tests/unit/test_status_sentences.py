from dataclasses import replace
from datetime import UTC, datetime

import pytest

from app.agents.status_sentences import describe_completion, describe_gaps, describe_status
from app.db.models import ProjectStatus
from app.retrieval.evidence import Evidence
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_facts import (
    ChecklistFact,
    MilestoneFact,
    PlannedIssueFact,
    ProjectState,
    RepositoryFact,
)
from app.retrieval.project_names import FoundProject

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
LAST_COMMIT = datetime(2026, 7, 9, 20, tzinfo=UTC)
LAST_PUSH = datetime(2026, 12, 23, tzinfo=UTC)
NAME = "technova/smart-attendance"
GITHUB = f"https://github.com/{NAME}"
PAGE = "/projects/18"
PROJECT = FoundProject(18, "Smart Attendance", "Machine Learning", "Smart Attendance", [NAME])
REPOSITORY = RepositoryFact(NAME, False, LAST_COMMIT, LAST_PUSH, NOW, 3, 5, "v0.2.0", LAST_PUSH)
MILESTONE = MilestoneFact(NAME, "v1.0", True, 1, 0, datetime(2026, 8, 31, tzinfo=UTC))
STATE = ProjectState(
    project_name="Smart Attendance",
    declared_status=ProjectStatus.IN_PROGRESS,
    declared_progress=80,
    repositories=[REPOSITORY],
    milestones=[MilestoneFact(NAME, "v0.2", False, 0, 5, LAST_COMMIT), MILESTONE],
    checklist_items=[
        ChecklistFact("Name the faces", True, Evidence(NAME, "af9e4a4", "README.md", 82)),
        ChecklistFact("Tell visitors apart", False, Evidence(NAME, "af9e4a4", "README.md", 86)),
    ],
    planned_issues=[PlannedIssueFact(NAME, "v1.0", 7, "Move to a newer TensorFlow")],
)
DESCRIBED_REPOSITORY = [
    EvidenceItem(
        f"{NAME}, a repository of Smart Attendance, is not archived on GitHub, its last commit was"
        " on 2026-07-09 and its last sync was on 2026-12-24. Its last push was on 2026-12-23, but a"
        " push can also bring older commits.",
        GITHUB,
    ),
    EvidenceItem(f"{NAME} has 3 open issues and 5 closed issues.", f"{GITHUB}/issues"),
    EvidenceItem(
        f"The latest release of {NAME} is v0.2.0, published on 2026-12-23.", f"{GITHUB}/releases"
    ),
    EvidenceItem(
        f"The milestone v1.0 of {NAME} is open with 1 open issue and 0 closed issues, and it was"
        " due on 2026-08-31.",
        f"{GITHUB}/milestones",
    ),
    EvidenceItem(
        f'Still to do for the milestone v1.0 of {NAME}: "Move to a newer TensorFlow" (issue 7).',
        f"{GITHUB}/issues/7",
    ),
]


def list_texts(items: list[EvidenceItem]) -> list[str]:
    return [item.text for item in items]


def test_status_says_whether_a_project_is_active_and_how_its_repositories_are() -> None:
    assert describe_status(PROJECT, STATE, NOW) == [
        EvidenceItem(
            "Smart Attendance is inactive, because it had no commit in 90 days. Its last change"
            " was the commit of 2026-07-09, 168 days ago.",
            PAGE,
        ),
        EvidenceItem("The people of Smart Attendance declare its status as in progress.", PAGE),
        *DESCRIBED_REPOSITORY,
    ]


def test_active_project_was_changed_as_many_days_ago_as_the_calendar_says() -> None:
    late_yesterday = datetime(2026, 12, 23, 23, tzinfo=UTC)
    state = replace(STATE, repositories=[replace(REPOSITORY, last_commit_at=late_yesterday)])

    assert describe_status(PROJECT, state, NOW)[0].text == (
        "Smart Attendance is active, because it had a commit in the last 90 days. Its last change"
        " was the commit of 2026-12-23, 1 day ago."
    )


def test_empty_repository_has_no_date_of_a_commit_or_a_push() -> None:
    empty = replace(REPOSITORY, last_commit_at=None, pushed_at=None)

    texts = list_texts(describe_status(PROJECT, replace(STATE, repositories=[empty]), NOW))

    assert texts[2] == (
        f"{NAME}, a repository of Smart Attendance, is not archived on GitHub and its last sync"
        " was on 2026-12-24."
    )


def test_completed_project_says_only_once_what_its_people_declare() -> None:
    state = replace(STATE, declared_status=ProjectStatus.COMPLETED)

    [first, second, *_] = list_texts(describe_status(PROJECT, state, NOW))

    assert first.startswith("Smart Attendance is completed, as its people declare. Its last")
    assert second == DESCRIBED_REPOSITORY[0].text


@pytest.mark.parametrize(
    ("due_on", "ending"),
    [
        (datetime(2026, 12, 23, tzinfo=UTC), "and it was due on 2026-12-23."),
        (datetime(2026, 12, 24, tzinfo=UTC), "and it is due on 2026-12-24."),
        (datetime(2027, 1, 15, tzinfo=UTC), "and it is due on 2027-01-15."),
        (None, "is open with 1 open issue and 0 closed issues."),
    ],
    ids=["yesterday", "today", "later", "no day"],
)
def test_milestone_is_due_until_its_day_is_over(due_on: datetime | None, ending: str) -> None:
    state = replace(STATE, milestones=[replace(MILESTONE, due_on=due_on)], planned_issues=[])

    assert list_texts(describe_status(PROJECT, state, NOW))[-1].endswith(ending)


def test_repository_without_a_release_or_with_a_draft_says_what_is_known() -> None:
    no_release = replace(REPOSITORY, latest_release=None, released_at=None)
    no_date = replace(REPOSITORY, released_at=None)
    state = replace(STATE, repositories=[no_release, no_date])

    texts = list_texts(describe_status(PROJECT, state, NOW))

    assert f"{NAME} has no release." in texts
    assert f"The latest release of {NAME} is v0.2.0." in texts


def test_completion_is_called_an_estimate_and_shows_its_signals_and_what_is_left() -> None:
    assert describe_completion(PROJECT, STATE, NOW) == [
        EvidenceItem(
            "Smart Attendance is an estimated 50 to 80% complete, by these signals: declared"
            " progress (80%), closed milestones (50%), closed issues (62%) and done items of the"
            " README checklist (50%). This is an estimate and not a measurement.",
            PAGE,
        ),
        EvidenceItem("The people of Smart Attendance declare that 80% of it is done.", PAGE),
        EvidenceItem("Smart Attendance has closed 1 of its 2 milestones.", PAGE),
        EvidenceItem("Smart Attendance has closed 5 of its 8 issues.", PAGE),
        EvidenceItem("Smart Attendance has done 1 of the 2 items in its README checklist.", PAGE),
        EvidenceItem(
            'Still to do in Smart Attendance, by the checklist in its README: "Tell visitors'
            ' apart".',
            f"{GITHUB}/blob/af9e4a4/README.md?plain=1#L86",
        ),
        *DESCRIBED_REPOSITORY,
    ]


def test_completion_that_only_the_declared_status_shows_is_one_percentage() -> None:
    state = replace(
        STATE,
        declared_status=ProjectStatus.COMPLETED,
        declared_progress=None,
        repositories=[],
        milestones=[],
        checklist_items=[],
        planned_issues=[],
    )

    assert list_texts(describe_completion(PROJECT, state, NOW)) == [
        "Smart Attendance is an estimated 100% complete, by these signals: declared completed"
        " (100%). This is an estimate and not a measurement.",
        "The people of Smart Attendance declare it completed.",
    ]


def test_completion_without_an_estimate_says_what_is_missing_and_still_counts_the_issues() -> None:
    state = replace(STATE, declared_progress=None, milestones=[], checklist_items=[])

    [no_estimate, issues, *_] = list_texts(describe_completion(PROJECT, state, NOW))

    assert no_estimate == (
        "There is no estimate of how complete Smart Attendance is, because it has no declared"
        " progress, no milestones and no README checklist."
    )
    assert issues == "Smart Attendance has closed 5 of its 8 issues."


def test_repository_that_is_not_synced_yet_is_named_as_missing_and_not_described() -> None:
    unsynced = RepositoryFact("technova/camera", False, None, None, None, 0, 0, None, None)
    state = replace(STATE, repositories=[REPOSITORY, unsynced])

    gaps = describe_gaps(PROJECT, state)

    assert gaps == [
        EvidenceItem(
            "technova/camera of Smart Attendance is not synced yet, so nothing is known about its"
            " files, commits and technologies.",
            "https://github.com/technova/camera",
        )
    ]
    assert describe_status(PROJECT, state, NOW)[2:] == DESCRIBED_REPOSITORY


def test_project_without_a_repository_says_that_nothing_is_known() -> None:
    state = replace(STATE, repositories=[], milestones=[], planned_issues=[])

    [gap] = describe_gaps(PROJECT, state)
    [status, _] = describe_status(PROJECT, state, NOW)

    assert gap.text.startswith("Smart Attendance has no linked repository, so nothing is known")
    assert status.text == (
        "Smart Attendance has no known commit, so nothing shows whether it is active."
    )


def test_archived_repositories_make_an_archived_project() -> None:
    state = replace(STATE, repositories=[replace(REPOSITORY, is_archived=True)])

    [project, _, repository, *_] = list_texts(describe_status(PROJECT, state, NOW))

    assert project.startswith("Smart Attendance is archived, because all its repositories are")
    assert repository.startswith(f"{NAME}, a repository of Smart Attendance, is archived on GitHub")


def test_long_list_of_open_work_is_cut() -> None:
    issue, open_item = STATE.planned_issues[0], STATE.checklist_items[1]
    state = replace(STATE, planned_issues=[issue] * 40, checklist_items=[open_item] * 40)

    texts = list_texts(describe_completion(PROJECT, state, NOW))

    assert len([text for text in texts if text.startswith("Still to do")]) == 30
