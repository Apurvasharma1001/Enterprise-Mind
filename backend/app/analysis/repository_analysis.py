"""Run the analyzers over one checked-out commit of a repository (FR-11 to FR-15, FR-33)."""

import asyncio
from dataclasses import dataclass
from pathlib import Path

from app.analysis.completion_signals import ChecklistItem, read_readme_checklist
from app.analysis.contributors import Contributor, summarize_contributors
from app.analysis.dataset_detector import DetectedDataset, detect_datasets
from app.analysis.file_inventory import (
    InventoryFile,
    build_file_inventory,
    is_test_path,
    list_tracked_files,
)
from app.analysis.manifests.reader import read_manifests
from app.analysis.technologies import DetectedTechnology, detect_technologies
from app.github.git_history import Commit, read_history


@dataclass(frozen=True)
class RepositoryAnalysis:
    """What the analyzers found in one commit of a repository."""

    files: list[InventoryFile]
    technologies: list[DetectedTechnology]
    datasets: list[DetectedDataset]
    contributors: list[Contributor]
    checklist_items: list[ChecklistItem]


async def analyze_clone(clone_path: Path, languages: list[str]) -> RepositoryAnalysis:
    """Find the facts that the files and the history of the checked-out commit give."""
    tracked_paths = await list_tracked_files(clone_path)
    history = await read_history(clone_path)
    files = await build_file_inventory(clone_path, tracked_paths, history)
    # The other analyzers read files and count commits without ever pausing, which would hold up
    # the event loop. In a thread they leave it free, so the worker's Kafka consumer keeps sending
    # its heartbeat and is not dropped from its group during a long analysis.
    return await asyncio.to_thread(
        analyze_files, clone_path, tracked_paths, history, files, languages
    )


def analyze_files(
    clone_path: Path,
    tracked_paths: list[str],
    history: list[Commit],
    files: list[InventoryFile],
    languages: list[str],
) -> RepositoryAnalysis:
    """Find the technologies, datasets, contributors and README checklist, given the inventory."""
    file_paths = [file.path for file in files]
    # Manifests are read among the inventory's files (D-36). Datasets are looked for in every
    # tracked file, as data often sits in the binary and large files the inventory leaves out
    # (D-37). Both leave out the tests, whose manifests and data are made up for the code under
    # test rather than used by the project; the inventory and the contributors keep them (D-46).
    paths_for_manifests = [path for path in file_paths if not is_test_path(path)]
    paths_for_datasets = [path for path in tracked_paths if not is_test_path(path)]
    dependencies = read_manifests(clone_path, paths_for_manifests)
    return RepositoryAnalysis(
        files=files,
        technologies=detect_technologies(dependencies, languages),
        datasets=detect_datasets(clone_path, paths_for_datasets),
        contributors=summarize_contributors(history, set(file_paths)),
        checklist_items=read_readme_checklist(clone_path, file_paths),
    )
