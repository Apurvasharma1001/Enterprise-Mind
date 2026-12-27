"""Ask questions as a demo person and watch the answers appear (FR-30, FR-31, D-62).

Run from the backend folder, with the data services, the model service and Ollama running:
    uv run python -m scripts.ask_as_user rohan.das@technova.test "How does login work?"

Each further question goes on from the ones before it, as in a chat (FR-43, D-64).
"""

import argparse
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.agents.answer import Answer
from app.agents.state import Statement
from app.agents.workflow import Connections
from app.auth.access_scope import resolve_access_scope
from app.config import Settings
from app.db.repositories.chats import MOST_EARLIER_QUESTIONS, EarlierQuestion
from app.db.session import create_database_engine, create_session_factory
from app.knowledge.graph_writer import create_graph_driver
from app.llm.ollama_client import OllamaClient
from scripts.search_as_user import open_search
from scripts.seed_demo_projects import find_person
from scripts.show_evidence import FAILURES, describe_items


def describe_statement(statement: Statement) -> str:
    """Write a statement with its sources behind it, such as "It is active. [E1, E3]"."""
    sources = f" [{', '.join(statement.sources)}]" if statement.sources else ""
    return f"{statement.sentence}{sources}"


@asynccontextmanager
async def open_connections(settings: Settings) -> AsyncIterator[Connections]:
    engine = create_database_engine(settings)
    try:
        async with (
            open_search(settings) as (_, chunk_search),
            create_graph_driver(settings) as graph,
            OllamaClient(settings.ollama_base_url, settings.ollama_model) as ollama,
        ):
            yield Connections(create_session_factory(engine), graph, chunk_search, ollama)
    finally:
        await engine.dispose()


async def ask(settings: Settings, email: str, questions: list[str]) -> None:
    earlier_questions: list[EarlierQuestion] = []
    async with open_connections(settings) as connections:
        async with connections.create_session() as session:
            scope = await resolve_access_scope(session, await find_person(session, email))
        for question in questions:
            answer = Answer(question, earlier_questions[-MOST_EARLIER_QUESTIONS:])
            async for progress in answer.write(connections, scope):
                if isinstance(progress, Statement):
                    print(describe_statement(progress), flush=True)
                elif progress.name == "memory":
                    print(f"\nIn full: {answer.question}", flush=True)
            print("\n".join(["", *describe_items(answer.sources)]))
            text = " ".join(statement.sentence for statement in answer.statements)
            earlier_questions.append(EarlierQuestion(answer.question, text))


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask questions as a demo person.")
    parser.add_argument("email", help="for example rohan.das@technova.test")
    parser.add_argument("questions", nargs="+", metavar="question")
    arguments = parser.parse_args()
    try:
        asyncio.run(ask(Settings(), arguments.email, arguments.questions))
    except FAILURES as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
