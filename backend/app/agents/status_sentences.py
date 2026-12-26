"""Put the status and the completion of a project into sentences (FR-32, FR-33, FR-44, D-61)."""

from datetime import datetime

from app.agents.wording import count_of, join_names
from app.db.models import ProjectStatus
from app.retrieval.evidence import link_project, link_repository
from app.retrieval.evidence_pack import LISTED_FACTS, EvidenceItem
from app.retrieval.project_estimates import (
    ACTIVE_PERIOD,
    Activity,
    SignalName,
    estimate_completion,
    judge_activity,
)
from app.retrieval.project_facts import MilestoneFact, ProjectState, RepositoryFact
from app.retrieval.project_names import FoundProject

ACTIVITIES = {
    Activity.COMPLETED: "is completed, as its people declare",
    Activity.ARCHIVED: "is archived, because all its repositories are archived on GitHub",
    Activity.ACTIVE: f"is active, because it had a commit in the last {ACTIVE_PERIOD.days} days",
    Activity.INACTIVE: f"is inactive, because it had no commit in {ACTIVE_PERIOD.days} days",
    Activity.UNKNOWN: "has no known commit, so nothing shows whether it is active",
}
# The Verification Agent looks for this, so that no answer gives an estimate as a fact (NFR-14).
ESTIMATE_NOTE = "This is an estimate and not a measurement."
SIGNALS = {
    SignalName.DECLARED_PROGRESS: "The people of {name} declare that {done}% of it is done.",
    SignalName.DECLARED_COMPLETED: "The people of {name} declare it completed.",
    SignalName.MILESTONES: "{name} has closed {done} of its {total} milestones.",
    SignalName.ISSUES: "{name} has closed {done} of its {total} issues.",
    SignalName.CHECKLIST: "{name} has done {done} of the {total} items in its README checklist.",
}


def describe_gaps(project: FoundProject, state: ProjectState) -> list[EvidenceItem]:
    """Name the repositories that are missing, so that finding nothing is not taken for a no."""
    unknown = "so nothing is known about its files, commits and technologies"
    if not state.repositories:
        text = f"{project.unique_name} has no linked repository, {unknown}."
        return [EvidenceItem(text, link_project(project.project_id))]
    return [
        EvidenceItem(
            f"{fact.repository_name} of {project.unique_name} is not synced yet, {unknown}.",
            link_repository(fact.repository_name),
        )
        for fact in state.repositories
        if fact.last_synced_at is None
    ]


def describe_status(
    project: FoundProject, state: ProjectState, now: datetime
) -> list[EvidenceItem]:
    """Tell whether a project is active and what its people declare, then how its repositories are.

    The last commit counts as the last change, not the last push (D-50).
    """
    name = project.unique_name
    page = link_project(project.project_id)
    text = f"{name} {ACTIVITIES[judge_activity(state, now)]}."
    if state.last_commit_at:
        days = count_of((now.date() - state.last_commit_at.date()).days, "day")
        text += f" Its last change was the commit of {state.last_commit_at:%Y-%m-%d}, {days} ago."
    items = [EvidenceItem(text, page)]
    if state.declared_status is not ProjectStatus.COMPLETED:
        declared = state.declared_status.replace("_", " ")
        items.append(EvidenceItem(f"The people of {name} declare its status as {declared}.", page))
    return items + describe_repositories(project, state, now)


def describe_completion(
    project: FoundProject, state: ProjectState, now: datetime
) -> list[EvidenceItem]:
    """Give the estimate with its signals, then what is left to do and the latest release."""
    name = project.unique_name
    page = link_project(project.project_id)
    estimate = estimate_completion(state)
    if estimate.percentage_range is None:
        text = (
            f"There is no estimate of how complete {name} is, because it has no declared"
            " progress, no milestones and no README checklist."
        )
    else:
        lowest, highest = estimate.percentage_range
        percentages = f"{lowest}%" if lowest == highest else f"{lowest} to {highest}%"
        signals = [f"{signal.name} ({signal.percentage}%)" for signal in estimate.signals]
        text = (
            f"{name} is an estimated {percentages} complete, by these signals:"
            f" {join_names(signals)}. {ESTIMATE_NOTE}"
        )
    counts = [
        SIGNALS[signal.name].format(name=name, done=signal.done, total=signal.total)
        for signal in estimate.signals
    ]
    not_done = [
        EvidenceItem(
            f'Still to do in {name}, by the checklist in its README: "{item.text}".',
            item.evidence.url,
        )
        for item in state.checklist_items
        if not item.is_done
    ]
    return [
        *(EvidenceItem(sentence, page) for sentence in [text, *counts]),
        *not_done[:LISTED_FACTS],
        *describe_repositories(project, state, now),
    ]


def describe_repositories(
    project: FoundProject, state: ProjectState, now: datetime
) -> list[EvidenceItem]:
    """Describe the synced repositories, their open milestones and the issues planned for these."""
    synced = [fact for fact in state.repositories if fact.last_synced_at]
    return [
        *(item for fact in synced for item in describe_repository(project, fact)),
        *(describe_milestone(fact, now) for fact in state.milestones if fact.is_open),
        *(
            EvidenceItem(
                f"Still to do for the milestone {issue.milestone} of {issue.repository_name}:"
                f' "{issue.title}" (issue {issue.number}).',
                link_repository(issue.repository_name, f"issues/{issue.number}"),
            )
            for issue in state.planned_issues[:LISTED_FACTS]
        ),
    ]


def describe_repository(project: FoundProject, fact: RepositoryFact) -> list[EvidenceItem]:
    """Give the dates, the number of issues and the latest release of a repository."""
    name = fact.repository_name
    dates = {"last commit": fact.last_commit_at, "last sync": fact.last_synced_at}
    state = [
        # Without the project's name, the model does not know whose repository this is.
        f"{name}, a repository of {project.unique_name}, is"
        f" {'archived' if fact.is_archived else 'not archived'} on GitHub",
        *(f"its {event} was on {date:%Y-%m-%d}" for event, date in dates.items() if date),
    ]
    # The date alone would pass for the day of the last change (D-50).
    push = (
        f" Its last push was on {fact.pushed_at:%Y-%m-%d}, but a push can also bring older commits."
        if fact.pushed_at
        else ""
    )
    issues = [
        count_of(fact.open_issues, "open issue"),
        count_of(fact.closed_issues, "closed issue"),
    ]
    release = f"{name} has no release."
    if fact.latest_release:
        published = f", published on {fact.released_at:%Y-%m-%d}" if fact.released_at else ""
        release = f"The latest release of {name} is {fact.latest_release}{published}."
    return [
        EvidenceItem(f"{join_names(state)}.{push}", link_repository(name)),
        EvidenceItem(f"{name} has {join_names(issues)}.", link_repository(name, "issues")),
        EvidenceItem(release, link_repository(name, "releases")),
    ]


def describe_milestone(fact: MilestoneFact, now: datetime) -> EvidenceItem:
    issues = [
        count_of(fact.open_issues, "open issue"),
        count_of(fact.closed_issues, "closed issue"),
    ]
    text = f"The milestone {fact.title} of {fact.repository_name} is open with {join_names(issues)}"
    if fact.due_on:
        due = "was due" if fact.due_on.date() < now.date() else "is due"
        text += f", and it {due} on {fact.due_on:%Y-%m-%d}"
    return EvidenceItem(f"{text}.", link_repository(fact.repository_name, "milestones"))
