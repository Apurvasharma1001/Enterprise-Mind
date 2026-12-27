from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.knowledge_graph import collect_shared_items
from app.agents.planner import Plan, Topic, find_planned_projects
from app.agents.research import collect_passages
from app.agents.structured_data import collect_facts
from app.auth.access_scope import ScopeRequired
from app.db.models import ProjectStatus, Rating, Role
from app.db.repositories import hierarchy_edits, project_edits, repository_links, user_edits
from app.db.repositories.chats import (
    add_question,
    find_chat_session,
    find_trace,
    list_earlier_questions,
    rate_answer,
)
from app.db.repositories.hierarchy import (
    get_department,
    get_team,
    get_user,
    list_departments,
    list_supervised_team_names,
    list_teams,
    list_users,
)
from app.db.repositories.projects import (
    belongs_to_project,
    get_project,
    get_project_repository,
    list_project_members,
    list_project_repositories,
    list_projects,
    list_repositories,
)
from app.github.repository_url import RepositoryReference
from app.retrieval import project_facts, project_graph, project_names
from app.retrieval.project_names import FoundProject
from app.retrieval.vector_search import ChunkSearch

pytestmark = pytest.mark.anyio

# The functions are typed to take an AccessScope; passing None proves they check at run time.
NO_SCOPE: Any = None
# A link must stop at the scope check, before it would need GitHub.
NO_GITHUB: Any = None
# So must a search or a read of the graph, before it would need Qdrant, a model or Neo4j.
NO_SERVICE: Any = None
HELLO_WORLD = RepositoryReference(owner="octocat", name="Hello-World")
QUESTION = "Who works on Search, and what does it share?"
PLAN = Plan(
    topics=[Topic.PEOPLE, Topic.CODE_SEARCH, Topic.SHARED],
    project="Search",
    language=None,
    folder=None,
    search="search",
)
SEARCH = FoundProject(1, "Search", "Platform", "Search", ["octocat/search"])

SCOPED_CALLS: dict[str, Callable[[AsyncSession], Awaitable[object]]] = {
    "list_departments": lambda session: list_departments(session, NO_SCOPE),
    "list_teams": lambda session: list_teams(session, NO_SCOPE),
    "list_users": lambda session: list_users(session, NO_SCOPE),
    "get_department": lambda session: get_department(session, NO_SCOPE, 1),
    "get_team": lambda session: get_team(session, NO_SCOPE, 1),
    "get_user": lambda session: get_user(session, NO_SCOPE, 1),
    "list_supervised_team_names": lambda session: list_supervised_team_names(session, NO_SCOPE, 1),
    "create_department": lambda session: hierarchy_edits.create_department(
        session, NO_SCOPE, "Research"
    ),
    "rename_department": lambda session: hierarchy_edits.rename_department(
        session, NO_SCOPE, 1, "Research"
    ),
    "create_team": lambda session: hierarchy_edits.create_team(
        session, NO_SCOPE, department_id=1, name="Mobile", supervisor_id=1
    ),
    "update_team": lambda session: hierarchy_edits.update_team(
        session, NO_SCOPE, 1, {"name": "Mobile"}
    ),
    "create_user": lambda session: user_edits.create_user(
        session,
        NO_SCOPE,
        email="dev.patel@technova.test",
        full_name="Dev Patel",
        github_username=None,
        role=Role.ORG_MANAGER,
        team_id=None,
        department_id=None,
    ),
    "update_user": lambda session: user_edits.update_user(
        session, NO_SCOPE, 1, {"full_name": "Dev Patel"}
    ),
    "list_projects": lambda session: list_projects(session, NO_SCOPE),
    "get_project": lambda session: get_project(session, NO_SCOPE, 1),
    "list_project_members": lambda session: list_project_members(session, NO_SCOPE, 1),
    "belongs_to_project": lambda session: belongs_to_project(session, NO_SCOPE, 1),
    "create_project": lambda session: project_edits.create_project(
        session,
        NO_SCOPE,
        team_id=1,
        name="Search",
        description=None,
        declared_status=ProjectStatus.PLANNED,
        declared_progress=None,
    ),
    "update_project": lambda session: project_edits.update_project(
        session, NO_SCOPE, 1, {"name": "Search"}
    ),
    "add_project_member": lambda session: project_edits.add_project_member(session, NO_SCOPE, 1, 1),
    "remove_project_member": lambda session: project_edits.remove_project_member(
        session, NO_SCOPE, 1, 1
    ),
    "list_repositories": lambda session: list_repositories(session, NO_SCOPE),
    "list_project_repositories": lambda session: list_project_repositories(session, NO_SCOPE, 1),
    "get_project_repository": lambda session: get_project_repository(session, NO_SCOPE, 1, 1),
    "link_repository": lambda session: repository_links.link_repository(
        session, NO_SCOPE, NO_GITHUB, 1, HELLO_WORLD
    ),
    "unlink_repository": lambda session: repository_links.unlink_repository(
        session, NO_SCOPE, 1, 1
    ),
    "find_projects": lambda session: project_names.find_projects(session, NO_SCOPE, "Search"),
    "find_projects_in_question": lambda session: project_names.find_projects_in_question(
        session, NO_SCOPE, QUESTION
    ),
    "find_planned_projects": lambda session: find_planned_projects(
        session, NO_SCOPE, PLAN, QUESTION
    ),
    "read_project_state": lambda session: project_facts.read_project_state(session, NO_SCOPE, 1),
    "list_people": lambda session: project_facts.list_people(session, NO_SCOPE, 1),
    "list_technologies": lambda session: project_facts.list_technologies(session, NO_SCOPE, 1),
    "list_datasets": lambda session: project_facts.list_datasets(session, NO_SCOPE, 1),
    "list_files": lambda session: project_facts.list_files(session, NO_SCOPE, 1),
    "read_project_graph": lambda session: project_graph.read_project_graph(
        NO_SERVICE, session, NO_SCOPE, 1
    ),
    "list_shared_items": lambda session: project_graph.list_shared_items(
        NO_SERVICE, session, NO_SCOPE, 1
    ),
    "find_chunks": lambda session: ChunkSearch(NO_SERVICE, NO_SERVICE).find_chunks(
        session, NO_SCOPE, "How does somebody log in?", limit=10
    ),
    "find_candidates": lambda session: ChunkSearch(NO_SERVICE, NO_SERVICE).find_candidates(
        session, NO_SCOPE, "How does somebody log in?"
    ),
    "collect_facts": lambda session: collect_facts(session, NO_SCOPE, PLAN, [SEARCH], QUESTION),
    "collect_shared_items": lambda session: collect_shared_items(
        NO_SERVICE, session, NO_SCOPE, PLAN, [SEARCH], QUESTION
    ),
    "collect_passages": lambda session: collect_passages(
        session, NO_SCOPE, ChunkSearch(NO_SERVICE, NO_SERVICE), PLAN, [SEARCH]
    ),
    "add_question": lambda session: add_question(session, NO_SCOPE, QUESTION, None),
    "find_chat_session": lambda session: find_chat_session(session, NO_SCOPE, 1),
    "list_earlier_questions": lambda session: list_earlier_questions(session, NO_SCOPE, 1),
    "find_trace": lambda session: find_trace(session, NO_SCOPE, 1),
    "rate_answer": lambda session: rate_answer(session, NO_SCOPE, 1, Rating.HELPFUL, None),
}


@pytest.mark.parametrize("call", SCOPED_CALLS.values(), ids=SCOPED_CALLS.keys())
async def test_scoped_reads_and_edits_refuse_to_run_without_a_scope(
    call: Callable[[AsyncSession], Awaitable[object]],
) -> None:
    # The session has no database, so the call must stop before it would need one.
    with pytest.raises(ScopeRequired):
        await call(AsyncSession())
