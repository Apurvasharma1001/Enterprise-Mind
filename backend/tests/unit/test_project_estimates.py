from datetime import UTC, datetime, timedelta

import pytest

from app.db.models import ProjectStatus
from app.retrieval.evidence import Evidence
from app.retrieval.project_estimates import (
    Activity,
    CompletionSignal,
    SignalName,
    estimate_completion,
    judge_activity,
)
from app.retrieval.project_facts import (
    ChecklistFact,
    MilestoneFact,
    ProjectState,
    RepositoryFact,
)

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)


def repository(
    days_since_commit: int | None = 1,
    *,
    is_archived: bool = False,
    open_issues: int = 0,
    closed_issues: int = 0,
) -> RepositoryFact:
    """A repository that somebody pushed to today."""
    return RepositoryFact(
        repository_name="technova/payment-service",
        is_archived=is_archived,
        last_commit_at=None if days_since_commit is None else NOW - timedelta(days_since_commit),
        pushed_at=NOW,
        last_synced_at=NOW,
        open_issues=open_issues,
        closed_issues=closed_issues,
        latest_release=None,
        released_at=None,
    )


def milestones(open_count: int, closed_count: int) -> list[MilestoneFact]:
    return [
        MilestoneFact("technova/payment-service", f"v0.{number}", number < open_count, 0, 0, None)
        for number in range(open_count + closed_count)
    ]


def checklist(open_count: int, done_count: int) -> list[ChecklistFact]:
    evidence = Evidence("technova/payment-service", "4f2a9c1", "README.md", 26)
    return [
        ChecklistFact(f"Step {number}", number >= open_count, evidence)
        for number in range(open_count + done_count)
    ]


def project_state(
    *repositories: RepositoryFact,
    status: ProjectStatus = ProjectStatus.IN_PROGRESS,
    progress: int | None = None,
    milestones: list[MilestoneFact] | None = None,
    checklist_items: list[ChecklistFact] | None = None,
) -> ProjectState:
    return ProjectState(
        project_name="Payment Service",
        declared_status=status,
        declared_progress=progress,
        repositories=list(repositories),
        milestones=milestones or [],
        checklist_items=checklist_items or [],
        planned_issues=[],
    )


@pytest.mark.parametrize(
    ("days_since_commit", "activity"),
    [(0, Activity.ACTIVE), (90, Activity.ACTIVE), (91, Activity.INACTIVE)],
)
def test_project_is_active_for_90_days_after_its_last_commit_whatever_was_pushed_since(
    days_since_commit: int, activity: Activity
) -> None:
    assert judge_activity(project_state(repository(days_since_commit)), NOW) is activity


def test_newest_commit_of_all_repositories_counts() -> None:
    state = project_state(repository(400), repository(None), repository(5))

    assert judge_activity(state, NOW) is Activity.ACTIVE


def test_project_declared_completed_is_completed_whether_or_not_somebody_commits() -> None:
    for days_since_commit in (1, 400):
        state = project_state(repository(days_since_commit), status=ProjectStatus.COMPLETED)

        assert judge_activity(state, NOW) is Activity.COMPLETED


def test_project_is_archived_only_when_all_its_repositories_are() -> None:
    archived = repository(1, is_archived=True)

    assert judge_activity(project_state(archived, archived), NOW) is Activity.ARCHIVED
    assert judge_activity(project_state(archived, repository(1)), NOW) is Activity.ACTIVE


def test_activity_is_unknown_without_a_repository_or_a_commit() -> None:
    assert judge_activity(project_state(), NOW) is Activity.UNKNOWN
    assert judge_activity(project_state(repository(None)), NOW) is Activity.UNKNOWN


def test_completion_reaches_from_the_lowest_to_the_highest_signal() -> None:
    state = project_state(
        repository(open_issues=2, closed_issues=4),
        progress=80,
        milestones=milestones(open_count=1, closed_count=2),
        checklist_items=checklist(open_count=2, done_count=4),
    )

    estimate = estimate_completion(state)

    assert estimate.percentage_range == (67, 80)
    assert estimate.signals == [
        CompletionSignal(SignalName.DECLARED_PROGRESS, 80, 100),
        CompletionSignal(SignalName.MILESTONES, 2, 3),
        CompletionSignal(SignalName.ISSUES, 4, 6),
        CompletionSignal(SignalName.CHECKLIST, 4, 6),
    ]


def test_issues_of_all_repositories_add_up() -> None:
    state = project_state(
        repository(open_issues=1, closed_issues=2), repository(open_issues=0, closed_issues=7)
    )

    [signal] = estimate_completion(state).signals

    assert signal == CompletionSignal(SignalName.ISSUES, 9, 10)


def test_closed_issues_alone_are_shown_but_give_no_estimate() -> None:
    estimate = estimate_completion(project_state(repository(open_issues=5, closed_issues=95)))

    assert estimate.percentage_range is None
    assert [signal.name for signal in estimate.signals] == [SignalName.ISSUES]


def test_project_without_any_signal_gets_no_estimate() -> None:
    estimate = estimate_completion(project_state(repository()))

    assert (estimate.signals, estimate.percentage_range) == ([], None)


def test_project_declared_completed_counts_as_100_percent_unless_it_declares_a_number() -> None:
    completed = estimate_completion(project_state(status=ProjectStatus.COMPLETED))
    nearly_completed = estimate_completion(
        project_state(status=ProjectStatus.COMPLETED, progress=95)
    )

    assert completed.signals == [CompletionSignal(SignalName.DECLARED_COMPLETED, 100, 100)]
    assert completed.percentage_range == (100, 100)
    assert nearly_completed.signals == [CompletionSignal(SignalName.DECLARED_PROGRESS, 95, 100)]
    assert nearly_completed.percentage_range == (95, 95)


@pytest.mark.parametrize(
    ("done", "total", "percentage"),
    [(2, 3, 67), (0, 1, 0), (299, 300, 99), (300, 300, 100)],
)
def test_share_is_100_percent_only_when_nothing_is_left(
    done: int, total: int, percentage: int
) -> None:
    assert CompletionSignal(SignalName.ISSUES, done, total).percentage == percentage
