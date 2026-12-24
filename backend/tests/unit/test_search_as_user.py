import pytest

from app.analysis.chunker import Chunk, ChunkKind
from app.retrieval.vector_search import FoundChunk
from scripts.search_as_user import describe_location

HEADER = "technova/shop app/login.py"


@pytest.mark.parametrize(
    ("start_line", "end_line", "header", "described"),
    [
        (8, 9, f"{HEADER}\nlog_in, log_out", ", lines 8 to 9: log_in, log_out"),
        (1, 7, HEADER, ", lines 1 to 7"),
        (None, None, f"{HEADER}\nLogging in", ": Logging in"),
    ],
    ids=["code", "lines outside any function", "notebook"],
)
def test_location_names_the_file_and_what_is_known_of_the_lines(
    start_line: int | None, end_line: int | None, header: str, described: str
) -> None:
    chunk = Chunk("app/login.py", "Python", ChunkKind.CODE, start_line, end_line, header, "text")

    location = describe_location(FoundChunk("technova/shop", "1111111", chunk))

    assert location == f"technova/shop app/login.py{described}"
