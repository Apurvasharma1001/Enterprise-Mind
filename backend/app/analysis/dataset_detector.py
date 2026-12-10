"""Find the datasets a repository uses, with the file and line that show each one (FR-13)."""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.analysis.dataset_rules import DatasetKind, DetectionRule, find_dataset_mentions

# Tabular files count anywhere. JSON is mostly configuration, so it counts only in a data folder.
DATA_FILE_SUFFIXES = frozenset({".csv", ".tsv", ".parquet", ".xlsx", ".xls"})
DATA_FOLDER_SUFFIXES = frozenset({".json", ".jsonl"})
DATA_FOLDERS = frozenset({"data", "dataset", "datasets"})
SEARCHED_SUFFIXES = frozenset({".py", ".ipynb", ".sh", ".md", ".rst"})
DOCUMENT_SUFFIXES = frozenset({".md", ".rst"})
# Python and shell scripts start a comment with "#". In a notebook's raw JSON a comment in a code
# cell looks like a Markdown heading, so notebooks keep calls on every line.
HASH_COMMENT_SUFFIXES = frozenset({".py", ".sh"})
# Saved plots can take a notebook well past the inventory's 1 MB while its code stays small.
MAX_SEARCHED_FILE_BYTES = 10 * 1024 * 1024
# git runs without Git LFS (D-34), so a file stored in LFS stays the small pointer file that
# names it, and the pointer starts with this line.
LFS_POINTER_START = b"version https://git-lfs.github.com/spec/v1"


@dataclass(frozen=True)
class DetectedDataset:
    name: str
    kind: DatasetKind
    evidence_path: str
    # None when the evidence is a whole file: a data file, an LFS pointer or a .dvc file.
    evidence_line: int | None
    detection_rule: DetectionRule


def detect_datasets(clone_path: Path, tracked_paths: list[str]) -> list[DetectedDataset]:
    """Find the data files among the tracked files and the datasets their text names."""
    datasets = []
    for path in tracked_paths:
        datasets += detect_in_file(clone_path, path)
    return keep_first_evidence(datasets)


def detect_in_file(clone_path: Path, path: str) -> list[DetectedDataset]:
    """Describe the dataset a file holds or points to, or the datasets its text names."""
    if PurePosixPath(path).suffix == ".dvc":
        # "dvc add crops.csv" writes crops.csv.dvc and keeps crops.csv itself out of git.
        name = PurePosixPath(path).stem
        return [DetectedDataset(name, DatasetKind.LOCAL_FILE, path, None, DetectionRule.DVC_FILE)]
    if is_data_file(path):
        is_pointer = is_lfs_pointer(clone_path / path)
        rule = DetectionRule.GIT_LFS_POINTER if is_pointer else DetectionRule.DATA_FILE
        name = PurePosixPath(path).name
        return [DetectedDataset(name, DatasetKind.LOCAL_FILE, path, None, rule)]
    if is_searched(path) and (clone_path / path).stat().st_size <= MAX_SEARCHED_FILE_BYTES:
        # A stray byte that is not UTF-8 should not hide the rest of the file.
        text = (clone_path / path).read_text(encoding="utf-8", errors="replace")
        # A link names where data comes from wherever it is written, but a loader call or a
        # download command shows use only where code runs it or a README says to (D-46).
        link_only_lines = find_link_only_lines(path, text)
        return [
            DetectedDataset(mention.name, mention.kind, path, mention.line, mention.rule)
            for mention in find_dataset_mentions(text)
            if mention.rule is DetectionRule.DATASET_LINK or mention.line not in link_only_lines
        ]
    return []


def is_data_file(path: str) -> bool:
    """Tell whether a path is a data file by its extension, and for JSON by its folder."""
    lowercase_path = PurePosixPath(path.lower())
    in_data_folder = not DATA_FOLDERS.isdisjoint(lowercase_path.parent.parts)
    return lowercase_path.suffix in DATA_FILE_SUFFIXES or (
        lowercase_path.suffix in DATA_FOLDER_SUFFIXES and in_data_folder
    )


def is_searched(path: str) -> bool:
    """Tell whether a file's text is searched for datasets: code, notebooks and documents."""
    return PurePosixPath(path.lower()).suffix in SEARCHED_SUFFIXES or is_readme(path)


def is_readme(path: str) -> bool:
    """Tell whether a file is a README, such as README.md, readme.rst or a plain README."""
    return PurePosixPath(path.lower()).name.startswith("readme")


def find_link_only_lines(path: str, text: str) -> set[int]:
    """Find the lines where only links count: comment lines, and documents other than READMEs."""
    lowercase_path = PurePosixPath(path.lower())
    lines = text.split("\n")
    if lowercase_path.suffix in DOCUMENT_SUFFIXES and not is_readme(path):
        return set(range(1, len(lines) + 1))
    if lowercase_path.suffix in HASH_COMMENT_SUFFIXES:
        # A comment after code on the same line is rare, and finding one needs a tokenizer.
        return {
            number for number, line in enumerate(lines, start=1) if line.lstrip().startswith("#")
        }
    return set()


def is_lfs_pointer(file_path: Path) -> bool:
    """Tell whether a checked-out file is the pointer Git LFS leaves in place of its content."""
    with file_path.open("rb") as file:
        return file.read(len(LFS_POINTER_START)) == LFS_POINTER_START


def keep_first_evidence(datasets: list[DetectedDataset]) -> list[DetectedDataset]:
    """Keep each dataset once per evidence file, at its first line, ordered by path and line."""
    ordered = sorted(
        datasets, key=lambda dataset: (dataset.evidence_path, dataset.evidence_line or 0)
    )
    first_of_key: dict[tuple[DatasetKind, str, str], DetectedDataset] = {}
    for dataset in ordered:
        first_of_key.setdefault((dataset.kind, dataset.name, dataset.evidence_path), dataset)
    return list(first_of_key.values())
