"""Demo repository stories: the tiny one in tests/fixtures, and the folder of the real ones."""

from pathlib import Path

from scripts.demo_story import RepositoryStory, read_story
from scripts.seed_hierarchy import PersonSeed

TINY_STORY = Path(__file__).resolve().parent / "fixtures" / "demo_repos" / "tiny-service"
DEMO_STORIES = Path(__file__).resolve().parents[2] / "data" / "demo_repos"
TINY_STORY_PEOPLE = [
    PersonSeed(
        full_name="Rohan Das",
        email="rohan.das@technova.test",
        commit_emails=["rohan.das@technova.test"],
    ),
    PersonSeed(
        full_name="Aditi Rao",
        email="aditi.rao@technova.test",
        commit_emails=["aditi.rao@technova.test"],
    ),
]


def read_tiny_story() -> RepositoryStory:
    return read_story(TINY_STORY, TINY_STORY_PEOPLE)
