"""The tiny demo repository story in tests/fixtures, for tests of the demo publishing scripts."""

from pathlib import Path

from scripts.demo_story import RepositoryStory, read_story
from scripts.seed_hierarchy import PersonSeed

TINY_STORY = Path(__file__).resolve().parent / "fixtures" / "demo_repos" / "tiny-service"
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
