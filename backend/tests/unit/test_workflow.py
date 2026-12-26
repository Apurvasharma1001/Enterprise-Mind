import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
IS_TRACED = """
import app.agents.workflow
from langsmith.utils import tracing_is_enabled
print(tracing_is_enabled())
"""


def test_nothing_is_sent_to_langsmith_even_if_the_environment_asks_for_it() -> None:
    # A process of its own, because LangSmith reads the environment only once.
    process = subprocess.run(
        [sys.executable, "-c", IS_TRACED],
        cwd=BACKEND,
        env=os.environ | {"LANGSMITH_TRACING": "true"},
        capture_output=True,
        text=True,
        check=True,
    )

    assert process.stdout == "False\n"
