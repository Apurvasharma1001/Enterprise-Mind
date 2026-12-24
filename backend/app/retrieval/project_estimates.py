"""Judge from a project's state whether it is active and how complete it is (D-23, D-50, D-57)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from app.db.models import ProjectStatus
from app.retrieval.project_facts import ProjectState

# A project with a commit in this time counts as active.
ACTIVE_PERIOD = timedelta(days=90)


class Activity(StrEnum):
    COMPLETED = "completed"
    ARCHIVED = "archived"
    ACTIVE = "active"
    INACTIVE = "inactive"
    # No commit is known: no repository is linked, or none is synced yet.
    UNKNOWN = "unknown"


class SignalName(StrEnum):
    DECLARED_PROGRESS = "declared progress"
    DECLARED_COMPLETED = "declared completed"
    MILESTONES = "closed milestones"
    ISSUES = "closed issues"
    CHECKLIST = "done items of the README checklist"


@dataclass(frozen=True)
class CompletionSignal:
    """One sign of how much is done, such as 4 of 6 issues; what is declared is out of 100."""

    name: SignalName
    done: int
    total: int

    @property
    def percentage(self) -> int:
        """The share that is done, which is 100 only when nothing is left."""
        rounded = round(100 * self.done / self.total)
        return rounded if self.done == self.total else min(rounded, 99)


@dataclass(frozen=True)
class CompletionEstimate:
    """The signals of a project and the range that they give, which is never a measurement."""

    signals: list[CompletionSignal]
    # The lowest and the highest signal; None when the signals say too little.
    percentage_range: tuple[int, int] | None


def judge_activity(state: ProjectState, now: datetime) -> Activity:
    """Tell whether a project is still worked on, by its last commit and not its last push."""
    if state.declared_status is ProjectStatus.COMPLETED:
        return Activity.COMPLETED
    if state.repositories and all(fact.is_archived for fact in state.repositories):
        return Activity.ARCHIVED
    if state.last_commit_at is None:
        return Activity.UNKNOWN
    is_recent = now - state.last_commit_at <= ACTIVE_PERIOD
    return Activity.ACTIVE if is_recent else Activity.INACTIVE


def estimate_completion(state: ProjectState) -> CompletionEstimate:
    """Estimate how complete a project is as the range of its signals (FR-33)."""
    signals = list_signals(state)
    # A project in use always has open issues, so issues alone say nothing about its completion.
    if all(signal.name is SignalName.ISSUES for signal in signals):
        return CompletionEstimate(signals, None)
    percentages = [signal.percentage for signal in signals]
    return CompletionEstimate(signals, (min(percentages), max(percentages)))


def list_signals(state: ProjectState) -> list[CompletionSignal]:
    """List the signals that a project has; what it lacks, such as milestones, gives none."""
    closed_issues = sum(fact.closed_issues for fact in state.repositories)
    open_issues = sum(fact.open_issues for fact in state.repositories)
    closed_milestones = sum(not milestone.is_open for milestone in state.milestones)
    done_items = sum(item.is_done for item in state.checklist_items)
    signals = [
        CompletionSignal(SignalName.MILESTONES, closed_milestones, len(state.milestones)),
        CompletionSignal(SignalName.ISSUES, closed_issues, closed_issues + open_issues),
        CompletionSignal(SignalName.CHECKLIST, done_items, len(state.checklist_items)),
    ]
    if state.declared_progress is not None:
        signals.insert(
            0, CompletionSignal(SignalName.DECLARED_PROGRESS, state.declared_progress, 100)
        )
    elif state.declared_status is ProjectStatus.COMPLETED:
        signals.insert(0, CompletionSignal(SignalName.DECLARED_COMPLETED, 100, 100))
    return [signal for signal in signals if signal.total > 0]
