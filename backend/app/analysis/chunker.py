"""Cut a repository's files into chunks that the search's models can read whole (FR-14, D-54)."""

import logging
import re
from dataclasses import dataclass
from enum import StrEnum
from math import ceil

from pydantic import ValidationError

from app.analysis.dataset_detector import is_readme
from app.analysis.languages import detect_language
from app.analysis.outline import Part, find_code_parts, find_headings, read_notebook

logger = logging.getLogger(__name__)

# The embedding model and the reranker read at most 512 tokens and ignore the rest (D-53). The
# distance to that leaves room for the header, and for estimates that are too low.
MAX_CHUNK_TOKENS = 400
MAX_CHUNK_LINES = 60
OVERLAP_LINES = 10
# The names of many small functions or headings would fill the room that the header has.
MAX_HEADER_NAME_CHARACTERS = 200
# What goes beyond this in a line is minified code, data or an image written as text.
MAX_LINE_CHARACTERS = 10_000
# The models cut a text at every symbol, and a long word into pieces of a few letters.
WORD_OR_SYMBOL = re.compile(r"[^\W_]+|[^\w\s]|_")
LETTERS_PER_TOKEN = 4
DOCUMENT_LANGUAGES = frozenset({"Markdown", "reStructuredText"})
NOTEBOOK_LANGUAGE = "Jupyter Notebook"


class ChunkKind(StrEnum):
    CODE = "code"
    README = "readme"
    DOC = "doc"


@dataclass(frozen=True)
class Chunk:
    path: str
    language: str | None
    kind: ChunkKind
    # None in a notebook, whose cells have no line numbers on GitHub.
    start_line: int | None
    end_line: int | None
    # Tells the models where the text comes from: the repository, the path and the names of the
    # functions, classes or headings that the lines belong to.
    header: str
    text: str

    @property
    def passage(self) -> str:
        """The text that the models read: where the lines come from, then the lines."""
        return f"{self.header}\n{self.text}"


def chunk_files(content_of_path: dict[str, bytes], repository_name: str) -> list[Chunk]:
    """Cut a repository's files into chunks, given the content of each path."""
    return [
        chunk
        for path, content in content_of_path.items()
        for chunk in chunk_file(path, content, repository_name)
    ]


def chunk_file(path: str, content: bytes, repository_name: str) -> list[Chunk]:
    """Cut a file into chunks; a file that the search leaves out gives none."""
    language = detect_language(path)
    kind = find_chunk_kind(path, language)
    if kind is None:
        return []
    try:
        lines, parts = read_lines_and_parts(path, content, language)
    except ValidationError:
        logger.warning("skipped notebook %s, which has no readable cells", path)
        return []
    chunks = []
    for start_row, end_row in split_rows(lines, {part.start_row for part in parts}):
        text_rows = [row for row in range(start_row, end_row) if lines[row].strip()]
        if not text_rows:
            continue
        first_row, last_row = text_rows[0], text_rows[-1]
        chunk_lines = [line[:MAX_LINE_CHARACTERS] for line in lines[first_row : last_row + 1]]
        is_notebook = language == NOTEBOOK_LANGUAGE
        chunks.append(
            Chunk(
                path=path,
                language=language,
                kind=kind,
                start_line=None if is_notebook else first_row + 1,
                end_line=None if is_notebook else last_row + 1,
                header=build_header(repository_name, path, parts, first_row, last_row),
                text="\n".join(chunk_lines),
            )
        )
    return chunks


def find_chunk_kind(path: str, language: str | None) -> ChunkKind | None:
    """Tell what a file's chunks hold, or return None for a file that the search leaves out."""
    if language is None or language in DOCUMENT_LANGUAGES:
        if is_readme(path):
            return ChunkKind.README
        return None if language is None else ChunkKind.DOC
    # JSON is mostly data, settings and lock files.
    return None if language == "JSON" else ChunkKind.CODE


def read_lines_and_parts(
    path: str, content: bytes, language: str | None
) -> tuple[list[str], list[Part]]:
    """Read a file's lines and find its parts by the rules of its language."""
    # A stray byte that is not UTF-8 should not hide the rest of the file, and utf-8-sig leaves
    # out the byte order mark that some editors write first.
    text = content.decode("utf-8-sig", errors="replace")
    # Windows ends a line with "\r\n".
    text = text.replace("\r\n", "\n")
    if language == NOTEBOOK_LANGUAGE:
        return read_notebook(text)
    lines = text.split("\n")
    if language is None or language in DOCUMENT_LANGUAGES:
        return lines, find_headings(lines)
    return lines, find_code_parts(path, language, lines)


def split_rows(lines: list[str], part_starts: set[int]) -> list[tuple[int, int]]:
    """Split a file into runs of rows that fit into a chunk, each as its first row and its end."""
    tokens = [estimate_tokens(line) for line in lines]
    runs = []
    start = 0
    while start < len(lines):
        end = find_full_end(tokens, start)
        next_start = end
        if end < len(lines):
            starts_inside = [row for row in range(start + 1, end + 1) if row in part_starts]
            if starts_inside:
                # The last part that starts here may not fit, so the next chunk begins with it.
                end = next_start = starts_inside[-1]
            else:
                # One part is too long for a chunk. Repeating the last lines, but no more than a
                # quarter of the chunk, keeps what lies across the cut together in one of the two.
                next_start = end - min(OVERLAP_LINES, (end - start) // 4)
        runs.append((start, end))
        start = next_start
    return runs


def find_full_end(tokens: list[int], start: int) -> int:
    """Return the row after the last one that still fits into a chunk; one row always fits."""
    end = start + 1
    total = tokens[start]
    while end < len(tokens) and end - start < MAX_CHUNK_LINES:
        total += tokens[end]
        if total > MAX_CHUNK_TOKENS:
            break
        end += 1
    return end


def estimate_tokens(line: str) -> int:
    """Estimate how many tokens the models make of a line, without their tokenizers."""
    return sum(ceil(len(word) / LETTERS_PER_TOKEN) for word in WORD_OR_SYMBOL.findall(line))


def build_header(
    repository_name: str, path: str, parts: list[Part], first_row: int, last_row: int
) -> str:
    """Name the repository, the file and the parts that some of the rows belong to."""
    names = [
        part.name
        for part in parts
        if part.name and part.start_row <= last_row and part.end_row > first_row
    ]
    joined_names = ", ".join(dict.fromkeys(names))[:MAX_HEADER_NAME_CHARACTERS]
    return f"{repository_name} {path}\n{joined_names}".strip()
