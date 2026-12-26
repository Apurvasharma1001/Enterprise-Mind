"""Put the people, technologies, datasets and files of a project into sentences (FR-34 to FR-37).

Each list starts with a sentence that sums it up. What the question names comes next (D-61).
"""

from collections.abc import Collection, Iterable
from itertools import batched

from app.agents.wording import (
    NAMES_PER_SENTENCE,
    count_and_name,
    count_of,
    join_first_names,
    join_names,
)
from app.analysis.dataset_rules import DatasetKind
from app.analysis.known_technologies import TechnologyCategory
from app.retrieval.evidence import Evidence, link_project, link_repository
from app.retrieval.evidence_pack import EvidenceItem, put_asked_first, shorten_list
from app.retrieval.project_facts import DatasetFact, FileFact, PersonFact, TechnologyFact
from app.retrieval.project_names import FoundProject

# How many people or datasets of each kind the first sentence names. Some projects have hundreds.
NAMED_AT_FIRST = 10
DATASET_ORIGINS = {
    DatasetKind.LOCAL_FILE: "a data file",
    DatasetKind.HUB: "from Hugging Face",
    DatasetKind.KAGGLE: "from Kaggle",
    DatasetKind.URL: "from the web",
    DatasetKind.LIBRARY: "loaded by a library",
}


def describe_people(
    project: FoundProject, people: list[PersonFact], question: str
) -> list[EvidenceItem]:
    """List the declared members and the other authors of commits, marked as such (FR-35)."""
    members = [person.name for person in people if person.is_declared_member]
    others = [person.name for person in people if not person.is_declared_member]
    groups = [
        count_and_name(members, "declared member", "declared members", NAMED_AT_FIRST),
        count_and_name(
            others, "other author of commits", "other authors of commits", NAMED_AT_FIRST
        ),
    ]
    total = (
        f"{project.unique_name} belongs to the team {project.team_name}. It has"
        f" {count_of(len(people), 'person', 'people')}: {join_names(groups)}."
        f"{name_most_active(people)}"
    )

    def name_person(person: PersonFact) -> str:
        # A question about one of the repositories is also about members without a commit in it.
        of_project = person.is_declared_member
        repositories = project.repository_names if of_project else person.repository_names
        return " ".join([person.name, *repositories])

    return shorten_list(
        EvidenceItem(total, link_project(project.project_id)),
        [
            describe_person(project, person)
            for person in put_asked_first(people, question, name_person)
        ],
    )


def name_most_active(people: list[PersonFact]) -> str:
    """Say who has the most commits, because the model does not notice when two have the same."""
    most = max((person.commit_count for person in people), default=0)
    names = [person.name for person in people if person.commit_count == most]
    if most == 0:
        return ""
    if len(names) == 1:
        return f" {names[0]} has the most commits: {most}."
    return f" {join_first_names(names, NAMED_AT_FIRST)} have the most commits: {most} each."


def describe_person(project: FoundProject, person: PersonFact) -> EvidenceItem:
    name = person.name
    if person.role:
        position = person.role.replace("_", " ")
        name += f" ({position}, team {person.team_name})" if person.team_name else f" ({position})"
    commits = count_of(person.commit_count, "commit")
    if person.last_commit_at:
        commits += f" in {join_names(person.repository_names)}"
        commits += f", the last on {person.last_commit_at:%Y-%m-%d}"
    if person.is_declared_member:
        text = f"{name} is a declared member of {project.unique_name} with {commits}."
        return EvidenceItem(text, link_project(project.project_id))
    text = f"{name} is not a declared member of {project.unique_name}, but has {commits}."
    return EvidenceItem(text, link_repository(person.repository_names[0], "commits"))


def describe_technologies(
    project: FoundProject, technologies: list[TechnologyFact], question: str
) -> list[EvidenceItem]:
    """Sum up what a project uses, then list it with its versions for each manifest (FR-34)."""
    name = project.unique_name
    page = link_project(project.project_id)
    facts_in: dict[Evidence, list[TechnologyFact]] = {}
    for fact in put_asked_first(
        technologies, question, lambda fact: f"{fact.name} {fact.evidence.repository_name}"
    ):
        facts_in.setdefault(fact.evidence, []).append(fact)
    entries = [
        EvidenceItem(
            f"{name} uses, according to {evidence.place} of {evidence.repository_name}:"
            f" {list_by_category(facts)}.",
            evidence.url,
        )
        for evidence, all_facts in facts_in.items()
        for facts in batched(all_facts, NAMES_PER_SENTENCE)
    ]
    if not any(evidence.path for evidence in facts_in):
        text = (
            f"It is not known which libraries {name} uses, because it has no dependency manifest."
        )
        entries.append(EvidenceItem(text, page))
    return shorten_list(EvidenceItem(sum_up_technologies(name, technologies), page), entries)


def sum_up_technologies(name: str, technologies: list[TechnologyFact]) -> str:
    """Name what a project uses, but only count its libraries, which can be many."""
    parts = []
    for category in TechnologyCategory:
        names = sorted({fact.name for fact in technologies if fact.category is category})
        if names and category is TechnologyCategory.LIBRARY:
            parts.append(count_of(len(names), "library", "libraries"))
        elif names:
            parts.append(name_category(category, names))
    return f"{name} uses {'; '.join(parts) or 'no known technology'}."


def list_by_category(facts: Iterable[TechnologyFact]) -> str:
    """Name technologies with their versions, those of one category together."""
    names_of: dict[TechnologyCategory, list[str]] = {}
    for fact in facts:
        with_version = f"{fact.name} {fact.version}" if fact.version else fact.name
        names_of.setdefault(fact.category, []).append(with_version)
    return "; ".join(name_category(category, names) for category, names in names_of.items())


def name_category(category: TechnologyCategory, names: list[str]) -> str:
    """Put the category before its names: "the languages CSS and TypeScript"."""
    plural = "libraries" if category is TechnologyCategory.LIBRARY else f"{category}s"
    return f"the {category if len(names) == 1 else plural} {join_names(names)}"


def describe_datasets(
    project: FoundProject, datasets: list[DatasetFact], question: str
) -> list[EvidenceItem]:
    """List the datasets of a project with the files and lines that show them (FR-37)."""
    name = project.unique_name
    page = link_project(project.project_id)
    if not datasets:
        text = f"It is not known whether {name} uses any dataset, because its files name none."
        return [EvidenceItem(text, page)]
    places_of: dict[tuple[str, DatasetKind, str], list[Evidence]] = {}
    for fact in put_asked_first(
        datasets, question, lambda fact: f"{fact.name} {fact.evidence.repository_name}"
    ):
        dataset = (fact.name, fact.kind, fact.evidence.repository_name)
        places_of.setdefault(dataset, []).append(fact.evidence)
    entries = [
        EvidenceItem(
            f"{name} uses the dataset {dataset_name} ({DATASET_ORIGINS[kind]}), according to"
            f" {join_names([evidence.place for evidence in places])} of {repository_name}.",
            places[0].url,
        )
        for (dataset_name, kind, repository_name), all_places in places_of.items()
        for places in batched(all_places, NAMES_PER_SENTENCE)
    ]
    found = dict.fromkeys((dataset_name, kind) for dataset_name, kind, _ in places_of)
    total = f"{name} uses {count_of(len(found), 'dataset')}: {name_by_origin(found)}."
    return shorten_list(EvidenceItem(total, page), entries)


def name_by_origin(datasets: Collection[tuple[str, DatasetKind]]) -> str:
    """Name datasets by where they are from: "2 data files (a and b) and 1 from Kaggle (c)"."""
    groups = []
    for kind, origin in DATASET_ORIGINS.items():
        names = [name for name, its_kind in datasets if its_kind is kind]
        is_file = kind is DatasetKind.LOCAL_FILE
        nouns = ("data file", "data files") if is_file else (origin, origin)
        if names:
            groups.append(count_and_name(names, *nouns, NAMED_AT_FIRST))
    return join_names(groups)


def describe_files(
    project: FoundProject,
    files: list[FileFact],
    language: str | None,
    folder: str | None,
    question: str,
) -> list[EvidenceItem]:
    """Count the files of a language or in a folder, then name them folder by folder (FR-36)."""
    name = project.unique_name
    kind = f"{language} file" if language else "file"
    where = f" in folders called {folder}" if folder else ""
    total = f"{name} has {count_of(len(files), kind)}{where}."
    if language and not files:
        # What was looked for may be neither, such as "image".
        total = f"{name} has no file{where} with the language or the ending {language}."
    paths_in: dict[tuple[str, str], list[str]] = {}
    for fact in put_asked_first(
        files, question, lambda fact: f"{fact.evidence.repository_name} {fact.evidence.place}"
    ):
        location = (fact.evidence.repository_name, fact.evidence.folder_url)
        paths_in.setdefault(location, []).append(fact.evidence.place)
    entries = [
        EvidenceItem(f"The {kind}s of {name} in {repository} include {join_names(paths)}.", url)
        for (repository, url), all_paths in paths_in.items()
        for paths in batched(all_paths, NAMES_PER_SENTENCE)
    ]
    return shorten_list(EvidenceItem(total, link_project(project.project_id)), entries)
