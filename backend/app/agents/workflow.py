"""The workflow that answers a question: plan, collect evidence, write and check (SRS 3.4, D-62).

In a chat, a step before these writes a question in full that goes on from earlier ones (D-64).
"""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass

import langsmith
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from neo4j import AsyncDriver
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.fixed_replies import (
    REST_IS_MISSING,
    has_nothing_to_look_up,
    say_no_answer,
    write_fixed_reply,
)
from app.agents.knowledge_graph import collect_shared_items
from app.agents.memory import complete_question
from app.agents.planner import Topic, find_planned_projects, plan_question
from app.agents.reasoning import write_statements
from app.agents.research import collect_passages
from app.agents.state import AnswerState, CheckedStatement, Statement, Verdict
from app.agents.structured_data import collect_facts
from app.agents.verification import check_statement, quote_item
from app.llm.ollama_client import OllamaClient
from app.retrieval.evidence_pack import build_evidence_pack
from app.retrieval.project_names import list_named_projects
from app.retrieval.vector_search import ChunkSearch

# LangGraph comes with LangSmith, which sends every question and answer to an online service if an
# environment variable asks for it. Here everything has to stay on this computer.
langsmith.configure(enabled=False)

COLLECTING_STEPS = ["structured_data", "knowledge_graph", "research"]


@dataclass(frozen=True)
class Connections:
    """The databases and models that the steps use."""

    # Steps that run at the same time cannot share a session.
    create_session: Callable[[], AbstractAsyncContextManager[AsyncSession]]
    graph: AsyncDriver
    chunk_search: ChunkSearch
    ollama: OllamaClient


def choose_first_step(state: AnswerState) -> str:
    return "memory" if state["earlier_questions"] else "planner"


async def write_in_full(state: AnswerState, runtime: Runtime[Connections]) -> AnswerState:
    """Replace the question, so the steps after this one need no other question of the chat."""
    question = await complete_question(
        runtime.context.ollama, state["question"], state["earlier_questions"]
    )
    return {"question": question}


async def make_plan(state: AnswerState, runtime: Runtime[Connections]) -> AnswerState:
    question = state["question"]
    plan = await plan_question(runtime.context.ollama, question)
    async with runtime.context.create_session() as session:
        projects = await find_planned_projects(session, state["scope"], plan, question)
    return {"plan": plan, "projects": projects}


def choose_next_steps(state: AnswerState) -> list[str]:
    """Collect evidence, unless a fixed reply is all that can be said."""
    if has_nothing_to_look_up(state["plan"], state["projects"]):
        return ["fixed_reply"]
    return COLLECTING_STEPS


async def give_fixed_reply(state: AnswerState, runtime: Runtime[Connections]) -> AnswerState:
    async with runtime.context.create_session() as session:
        visible_projects = await list_named_projects(session, state["scope"])
    reply = write_fixed_reply(state["plan"], state["projects"], visible_projects)
    statement = Statement(sentence=reply, sources=[])
    runtime.stream_writer(statement)
    return {"statements": [statement]}


async def look_up_facts(state: AnswerState, runtime: Runtime[Connections]) -> AnswerState:
    async with runtime.context.create_session() as session:
        facts = await collect_facts(
            session, state["scope"], state["plan"], state["projects"], state["question"]
        )
    return {"facts": facts}


async def look_up_shared_items(state: AnswerState, runtime: Runtime[Connections]) -> AnswerState:
    connections = runtime.context
    async with connections.create_session() as session:
        shared_items = await collect_shared_items(
            connections.graph,
            session,
            state["scope"],
            state["plan"],
            state["projects"],
            state["question"],
        )
    return {"shared_items": shared_items}


async def search_passages(state: AnswerState, runtime: Runtime[Connections]) -> AnswerState:
    connections = runtime.context
    async with connections.create_session() as session:
        passages = await collect_passages(
            session, state["scope"], connections.chunk_search, state["plan"], state["projects"]
        )
    return {"passages": passages}


def pack_evidence(state: AnswerState) -> AnswerState:
    groups = [*state["facts"], *state["shared_items"], state["passages"]]
    return {"evidence": build_evidence_pack(groups)}


async def write_answer(state: AnswerState, runtime: Runtime[Connections]) -> AnswerState:
    """Send each statement as soon as it is written and checked; none means no answer."""
    evidence = state["evidence"]
    statements: list[Statement] = []
    checks: list[CheckedStatement] = []

    def send(shown: list[Statement]) -> None:
        for statement in shown:
            if statement not in statements:
                statements.append(statement)
                runtime.stream_writer(statement)

    if state["plan"].topics == [Topic.FILE_LIST]:
        # Of a long list, the model leaves out files. The facts name them all.
        send([quote_item(number, item) for number, item in evidence.items()])
    elif evidence:
        async for statement in write_statements(
            runtime.context.ollama, state["question"], evidence
        ):
            check = check_statement(statement, evidence, state["question"])
            checks.append(check)
            send(check.shown)
    if statements and any(check.verdict is Verdict.NO_SOURCE for check in checks):
        send([Statement(sentence=REST_IS_MISSING, sources=[])])
    return {"checks": checks, "statements": statements}


def choose_after_answer(state: AnswerState) -> str:
    """Look further when the facts hold no answer, but only once."""
    if state["statements"]:
        return END
    # What other projects use is not in the documents of this one.
    is_final = {Topic.CODE_SEARCH, Topic.SHARED}.intersection(state["plan"].topics)
    return "no_answer" if is_final else "wider_search"


async def widen_search(state: AnswerState, runtime: Runtime[Connections]) -> AnswerState:
    """Search the code and the documents for what the facts do not say, such as a reason."""
    changes = {"topics": [Topic.CODE_SEARCH], "search": state["question"]}
    plan = state["plan"].model_copy(update=changes)
    found = await search_passages({**state, "plan": plan}, runtime)
    return {"plan": plan, **found}


def give_no_answer(state: AnswerState, runtime: Runtime[Connections]) -> AnswerState:
    statements = say_no_answer(state["evidence"])
    for statement in statements:
        runtime.stream_writer(statement)
    return {"statements": statements}


def build_workflow() -> CompiledStateGraph[AnswerState, Connections, AnswerState, AnswerState]:
    """Connect the steps. The three that collect evidence run at the same time.

    If the facts hold no answer, the workflow searches the code and the documents and tries again.
    """
    workflow = StateGraph(AnswerState, context_schema=Connections)
    workflow.add_node("memory", write_in_full)
    workflow.add_node("planner", make_plan)
    workflow.add_node("fixed_reply", give_fixed_reply)
    workflow.add_node("structured_data", look_up_facts)
    workflow.add_node("knowledge_graph", look_up_shared_items)
    workflow.add_node("research", search_passages)
    workflow.add_node("evidence_pack", pack_evidence)
    workflow.add_node("reasoning", write_answer)
    workflow.add_node("wider_search", widen_search)
    workflow.add_node("no_answer", give_no_answer)
    workflow.add_conditional_edges(START, choose_first_step, ["memory", "planner"])
    workflow.add_edge("memory", "planner")
    workflow.add_conditional_edges("planner", choose_next_steps, ["fixed_reply", *COLLECTING_STEPS])
    workflow.add_edge(COLLECTING_STEPS, "evidence_pack")
    workflow.add_edge("evidence_pack", "reasoning")
    workflow.add_conditional_edges(
        "reasoning", choose_after_answer, ["wider_search", "no_answer", END]
    )
    workflow.add_edge("wider_search", "evidence_pack")
    workflow.add_edge("fixed_reply", END)
    workflow.add_edge("no_answer", END)
    return workflow.compile()


answer_workflow = build_workflow()
