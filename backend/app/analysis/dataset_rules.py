"""Patterns that find the datasets named in code, notebooks and READMEs (FR-13)."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


class DatasetKind(StrEnum):
    LOCAL_FILE = "local_file"
    HUB = "hub"
    KAGGLE = "kaggle"
    URL = "url"
    # A dataset that a library downloads by name, such as torchvision's MNIST.
    LIBRARY = "library"


class DetectionRule(StrEnum):
    DATA_FILE = "data_file"
    GIT_LFS_POINTER = "git_lfs_pointer"
    DVC_FILE = "dvc_file"
    PANDAS_READER = "pandas_reader"
    HUGGING_FACE_LOADER = "hugging_face_loader"
    TORCHVISION_DATASET = "torchvision_dataset"
    KAGGLE_DOWNLOAD = "kaggle_download"
    DATASET_LINK = "dataset_link"


@dataclass(frozen=True)
class DatasetMention:
    name: str
    kind: DatasetKind
    rule: DetectionRule
    line: int


# A reader turns the text a rule's pattern captured into the name and kind of each dataset.
NameAndKind = tuple[str, DatasetKind]
MentionReader = Callable[[str], list[NameAndKind]]

# A string as Python writes it, with an optional prefix such as r or f. A notebook holds its
# code in JSON strings, which put a backslash before each double quote, so one is allowed.
QUOTED_STRING = r"""[rRbBuUfF]{0,2}\\?["']([^"'\n]+?)\\?["']"""
PANDAS_READER = re.compile(r"\bread_(?:csv|table|excel|parquet|json|feather)\(\s*" + QUOTED_STRING)
HUGGING_FACE_LOADER = re.compile(r"\bload_dataset\(\s*" + QUOTED_STRING)
TORCHVISION_CLASS = re.compile(r"\bdatasets\.([A-Z]\w*)\(")
TORCHVISION_IMPORT = re.compile(r"\bfrom\s+torchvision\.datasets(?:\.\w+)?\s+import\s+\(?([\w ,]+)")
# Newer versions of the Kaggle tool take the dataset without -d.
KAGGLE_COMMAND = re.compile(
    r"\bkaggle\s+datasets\s+download\s+(?:(?:-d|--dataset)\s+)?([\w-]+/[\w.-]+)"
)
# kagglehub may add a version after the dataset: "owner/name/versions/2".
KAGGLEHUB_DOWNLOAD = re.compile(r"""\bdataset_download\(\s*\\?["']([\w-]+/[\w.-]+)""")
KAGGLE_LINK = re.compile(r"\bkaggle\.com/datasets/([\w-]+/[\w.-]+)")
HUGGING_FACE_LINK = re.compile(r"\bhuggingface\.co/datasets/([\w.-]+(?:/[\w.-]+)?)")
UCI_LINK = re.compile(r"""(https?://archive\.ics\.uci\.edu/[^\s"'<>()\\]+)""")

URL_SCHEME = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://")
# Parts of a path that the code fills in when it runs, as in f"{split}.csv" or "*.csv".
PLACEHOLDER_CHARACTERS = ("{", "*", "%")
# A Hub dataset is "name" or "owner/name"; a path such as "./data" is a folder on disk.
HUB_DATASET_ID = re.compile(r"[\w-][\w.-]*(?:/[\w.-]+)?")
# Hugging Face's generic loaders read files the code lists, as in load_dataset("csv",
# data_files="crops.csv"); they name a format, not a dataset on the Hub.
GENERIC_HUGGING_FACE_LOADERS = frozenset(
    {
        "arrow",
        "audiofolder",
        "csv",
        "imagefolder",
        "json",
        "pandas",
        "parquet",
        "sql",
        "text",
        "videofolder",
        "webdataset",
        "xml",
    }
)
# torchvision classes that read images from a folder, or make them up, rather than a dataset.
GENERIC_TORCHVISION_CLASSES = frozenset(
    {"DatasetFolder", "FakeData", "ImageFolder", "VisionDataset"}
)


def read_file_reference(written: str) -> list[NameAndKind]:
    """Name the dataset a written path or URL refers to: the URL itself, or the file's name."""
    if URL_SCHEME.match(written):
        return [(written, DatasetKind.URL)]
    # A path is relative to wherever the code runs, so only the file's name can be matched
    # with a data file of the repository. Windows paths use backslashes.
    file_name = re.split(r"[/\\]", written)[-1]
    if not file_name or any(character in file_name for character in PLACEHOLDER_CHARACTERS):
        return []
    return [(file_name, DatasetKind.LOCAL_FILE)]


def read_hub_dataset(written: str) -> list[NameAndKind]:
    """Name the Hub dataset given to load_dataset, unless it is a generic loader or a folder."""
    if written in GENERIC_HUGGING_FACE_LOADERS or not HUB_DATASET_ID.fullmatch(written):
        return []
    return [(written, DatasetKind.HUB)]


def read_torchvision_classes(written: str) -> list[NameAndKind]:
    """Name the torchvision datasets in a class name or an import list such as "MNIST, SVHN"."""
    # Each imported name may be renamed: "CIFAR10 as Cifar".
    names = [part.split()[0] for part in written.split(",") if part.strip()]
    return [
        (name, DatasetKind.LIBRARY)
        for name in names
        if name[0].isupper() and name not in GENERIC_TORCHVISION_CLASSES
    ]


def read_kaggle_dataset(written: str) -> list[NameAndKind]:
    """Name a Kaggle dataset as Kaggle writes it, in lower case."""
    # A link at the end of a sentence is followed by its full stop.
    return [(written.lower().rstrip("."), DatasetKind.KAGGLE)]


def read_hub_link(written: str) -> list[NameAndKind]:
    """Name the Hub dataset a Hugging Face link points to."""
    return [(written.rstrip("."), DatasetKind.HUB)]


def read_link(written: str) -> list[NameAndKind]:
    """Name a dataset by its link, without the punctuation that may follow it in a sentence."""
    return [(written.rstrip(".,"), DatasetKind.URL)]


TEXT_RULES: list[tuple[DetectionRule, re.Pattern[str], MentionReader]] = [
    (DetectionRule.PANDAS_READER, PANDAS_READER, read_file_reference),
    (DetectionRule.HUGGING_FACE_LOADER, HUGGING_FACE_LOADER, read_hub_dataset),
    (DetectionRule.KAGGLE_DOWNLOAD, KAGGLE_COMMAND, read_kaggle_dataset),
    (DetectionRule.KAGGLE_DOWNLOAD, KAGGLEHUB_DOWNLOAD, read_kaggle_dataset),
    (DetectionRule.DATASET_LINK, KAGGLE_LINK, read_kaggle_dataset),
    (DetectionRule.DATASET_LINK, HUGGING_FACE_LINK, read_hub_link),
    (DetectionRule.DATASET_LINK, UCI_LINK, read_link),
]
# datasets.MNIST(...) could be a class of another library, so these rules apply only to a file
# that mentions torchvision, usually through "from torchvision import datasets".
TORCHVISION_RULES: list[tuple[DetectionRule, re.Pattern[str], MentionReader]] = [
    (DetectionRule.TORCHVISION_DATASET, TORCHVISION_CLASS, read_torchvision_classes),
    (DetectionRule.TORCHVISION_DATASET, TORCHVISION_IMPORT, read_torchvision_classes),
]


def find_dataset_mentions(text: str) -> list[DatasetMention]:
    """Find the datasets that a source file, notebook or README names, in the order of lines."""
    rules = (TEXT_RULES + TORCHVISION_RULES) if "torchvision" in text else TEXT_RULES
    mentions = []
    for rule, pattern, read_mention in rules:
        # The patterns search the whole text, so a call may go on to the next line; the line
        # recorded is the one where the match starts.
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            mentions += [
                DatasetMention(name, kind, rule, line)
                for name, kind in read_mention(match.group(1))
            ]
    return sorted(mentions, key=lambda mention: mention.line)
