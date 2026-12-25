"""Send a sentence to the language model and print its reply as it is written (D-59).

This shows whether the backend reaches the model. The model sees nothing but the sentence, so it
knows nothing about the projects. Run from the backend folder, with Ollama running on Windows and
the container ollama-proxy started:
    uv run python -m scripts.ask_model "Say hello in five words."
"""

import argparse
import asyncio
import time

from app.config import Settings
from app.llm.ollama_client import LanguageModelFailed, OllamaClient


async def print_reply(settings: Settings, sentence: str) -> None:
    """Print each piece of the reply when it arrives, and at the end how long they took."""
    started = time.perf_counter()
    arrivals = []
    async with OllamaClient(settings.ollama_base_url, settings.ollama_model) as ollama:
        async for piece in ollama.stream_reply([{"role": "user", "content": sentence}]):
            arrivals.append(time.perf_counter() - started)
            print(piece, end="", flush=True)
    print(f"\n{ollama.model}: began after {arrivals[0]:.1f} s, finished after {arrivals[-1]:.1f} s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Send a sentence to the language model.")
    parser.add_argument("sentence")
    arguments = parser.parse_args()
    try:
        asyncio.run(print_reply(Settings(), arguments.sentence))
    except LanguageModelFailed as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
