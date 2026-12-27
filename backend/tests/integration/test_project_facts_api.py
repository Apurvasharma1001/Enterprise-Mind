from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.completion_signals import ChecklistItem
from app.analysis.contributors import Contributor
from app.analysis.dataset_detector import DetectedDataset
from app.analysis.dataset_rules import DatasetKind, DetectionRule
from app.analysis.file_inventory import InventoryFile
from app.analysis.known_technologies import TechnologyCategory
from app.analysis.technologies import DetectedTechnology, TechnologySource
from app.db.models import Project, ProjectStatus, Repository, User
from app.github.repository_facts import GitHubIssue, GitHubMilestone
from app.knowledge.contributor_links import link_contributors
from app.knowledge.postgres_writer import (
    replace_checklist_items,
    replace_contributors,
    replace_datasets,
    replace_files,
    replace_issues,
    replace_milestones,
    replace_technologies,
)

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]

AUTUMN = datetime(2026, 10, 5, tzinfo=UTC)
AUTUMN_IN_JSON = "2026-10-05T00:00:00Z"
NAME = "technova/payment-gateway"
GITHUB = f"https://github.com/{NAME}"


def facts_url(project_id: int) -> str:
    return f"/api/projects/{project_id}/facts"


def file_evidence(place: str, page: str) -> dict[str, str]:
    return {"repository_name": NAME, "place": place, "url": f"{GITHUB}/blob/4f2a9c1/{page}"}


@pytest.fixture
async def synced_project(
    session: AsyncSession,
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> Project:
    """The Payment Gateway of Vikram's team after a sync that found one fact of each kind."""
    repository = linked_repositories["Payment Gateway"]
    repository.last_synced_sha = "4f2a9c1"
    repository.last_synced_at = AUTUMN
    rohan = Contributor("Rohan Das", "rohan.das@technova.test", None, 3, AUTUMN, AUTUMN, [])
    fastapi = DetectedTechnology(
        "FastAPI", TechnologyCategory.FRAMEWORK, ">=0.115", TechnologySource.MANIFEST, "setup.py"
    )
    sales = DetectedDataset(
        "sales.csv", DatasetKind.LOCAL_FILE, "report.py", 12, DetectionRule.PANDAS_READER
    )
    issue = GitHubIssue(6, False, "Retry callbacks", "open", AUTUMN, None, "v1.1")
    checklist_item = ChecklistItem("README.md", 26, "Idempotency keys", is_done=False)
    await replace_contributors(session, repository.id, [rohan])
    await link_contributors(session)
    await replace_technologies(session, repository.id, [fastapi])
    await replace_datasets(session, repository.id, [sales])
    await replace_files(
        session, repository.id, [InventoryFile("report.py", "Python", 9, None, None)]
    )
    await replace_milestones(session, repository.id, [GitHubMilestone("v1.1", "open", 1, 0, None)])
    await replace_issues(session, repository.id, [issue])
    await replace_checklist_items(session, repository.id, [checklist_item])
    project = demo_projects["Payment Gateway"]
    project.declared_status = ProjectStatus.IN_PROGRESS
    project.declared_progress = 80
    return project


@pytest.fixture
async def facts(
    client: AsyncClient,
    demo_users: dict[str, User],
    synced_project: Project,
    auth_header: AuthHeader,
) -> dict[str, Any]:
    """The reply about the synced project that Vikram of the same team gets."""
    response = await client.get(
        facts_url(synced_project.id), headers=auth_header(demo_users["Vikram"])
    )
    return response.json()


async def test_supervisor_with_two_teams_gets_the_facts_of_both_and_of_no_other_team(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    headers = auth_header(demo_users["Kavya"])

    replies = {
        name: (await client.get(facts_url(project.id), headers=headers)).status_code
        for name, project in demo_projects.items()
    }

    assert replies == {"Deploy Pipeline": 200, "Payment Gateway": 200, "Sales Dashboard": 404}


async def test_project_of_another_team_gets_the_same_reply_as_one_that_does_not_exist(
    client: AsyncClient,
    demo_users: dict[str, User],
    synced_project: Project,
    auth_header: AuthHeader,
) -> None:
    # Rohan is in the Platform team. Commits in the Payment Gateway do not open its page.
    headers = auth_header(demo_users["Rohan"])

    hidden = await client.get(facts_url(synced_project.id), headers=headers)
    missing = await client.get(facts_url(synced_project.id + 1000), headers=headers)

    assert (hidden.status_code, hidden.json()) == (404, {"detail": "Project not found"})
    assert (missing.status_code, missing.json()) == (hidden.status_code, hidden.json())


async def test_estimate_comes_with_the_counts_of_its_signals(facts: dict[str, Any]) -> None:
    assert facts["completion"] == {
        "percentage_range": [0, 80],
        "signals": [
            {"name": "declared progress", "done": 80, "total": 100, "percentage": 80},
            {"name": "closed milestones", "done": 0, "total": 1, "percentage": 0},
            {"name": "closed issues", "done": 0, "total": 1, "percentage": 0},
            {
                "name": "done items of the README checklist",
                "done": 0,
                "total": 1,
                "percentage": 0,
            },
        ],
    }


async def test_repository_milestone_and_issue_link_to_their_pages_on_github(
    facts: dict[str, Any],
) -> None:
    assert facts["last_commit_at"] == AUTUMN_IN_JSON
    # Whether the project is active depends on the day of the test.
    assert facts["activity"] in ("active", "inactive")
    assert facts["repositories"] == [
        {
            "repository_name": NAME,
            "url": GITHUB,
            "is_archived": False,
            "last_commit_at": AUTUMN_IN_JSON,
            "pushed_at": None,
            "last_synced_at": AUTUMN_IN_JSON,
            "open_issues": 1,
            "closed_issues": 0,
            "latest_release": None,
        }
    ]
    milestone = {"title": "v1.1", "is_open": True, "due_on": None}
    assert facts["milestones"] == [
        {"repository_name": NAME, "url": f"{GITHUB}/milestones", **milestone}
    ]
    issue = {"milestone": "v1.1", "number": 6, "title": "Retry callbacks"}
    assert facts["planned_issues"] == [
        {"repository_name": NAME, "url": f"{GITHUB}/issues/6", **issue}
    ]


async def test_author_of_another_team_is_listed_without_role_and_team(
    facts: dict[str, Any],
) -> None:
    assert facts["people"] == [
        {
            "name": "Vikram Singh",
            "role": "member",
            "team_name": "Payments",
            "is_declared_member": True,
            "commit_count": 0,
            "last_commit_at": None,
        },
        # Vikram may not see Rohan of the Platform team, so only the name in git is shown.
        {
            "name": "Rohan Das",
            "role": None,
            "team_name": None,
            "is_declared_member": False,
            "commit_count": 3,
            "last_commit_at": AUTUMN_IN_JSON,
        },
    ]


async def test_what_was_found_in_files_links_to_the_line_where_one_is_known(
    facts: dict[str, Any],
) -> None:
    assert facts["checklist_items"] == [
        {
            "text": "Idempotency keys",
            "is_done": False,
            "evidence": file_evidence("README.md line 26", "README.md?plain=1#L26"),
        }
    ]
    assert facts["technologies"] == [
        {
            "name": "FastAPI",
            "category": "framework",
            "version": ">=0.115",
            "evidence": file_evidence("setup.py", "setup.py"),
        }
    ]
    assert facts["datasets"] == [
        {
            "name": "sales.csv",
            "kind": "local_file",
            "evidence": file_evidence("report.py line 12", "report.py?plain=1#L12"),
        }
    ]
    assert facts["files"] == [
        {"language": "Python", "evidence": file_evidence("report.py", "report.py")}
    ]


async def test_project_that_is_not_synced_yet_has_no_estimate_and_no_known_activity(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
    auth_header: AuthHeader,
) -> None:
    response = await client.get(
        facts_url(demo_projects["Deploy Pipeline"].id), headers=auth_header(demo_users["Rohan"])
    )

    facts = response.json()
    assert (facts["activity"], facts["last_commit_at"]) == ("unknown", None)
    assert facts["completion"] == {"percentage_range": None, "signals": []}
    [repository] = facts["repositories"]
    assert (repository["repository_name"], repository["last_synced_at"]) == (
        "technova/deploy-pipeline",
        None,
    )
    assert [person["name"] for person in facts["people"]] == ["Rohan Das"]
    assert facts["technologies"] == facts["datasets"] == facts["files"] == []
