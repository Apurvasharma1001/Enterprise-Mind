from app.analysis.dataset_rules import find_dataset_mentions


def describe_mentions(text: str) -> list[str]:
    # One "line kind rule name" string per mention, so a test reads like a list of findings.
    return [
        f"{mention.line} {mention.kind} {mention.rule} {mention.name}"
        for mention in find_dataset_mentions(text)
    ]


def test_pandas_readers_name_a_local_file_by_its_file_name() -> None:
    text = "\n".join(
        [
            'crops = pd.read_csv("../data/crops.csv")',
            "rain = pd.read_parquet('rain.parquet')",
        ]
    )

    assert describe_mentions(text) == [
        "1 local_file pandas_reader crops.csv",
        "2 local_file pandas_reader rain.parquet",
    ]


def test_pandas_reader_given_a_url_names_the_url() -> None:
    text = 'iris = pd.read_csv("https://example.org/data/iris.csv")'

    assert describe_mentions(text) == ["1 url pandas_reader https://example.org/data/iris.csv"]


def test_windows_paths_name_the_file() -> None:
    text = "\n".join(
        [
            r'rain = pd.read_excel(r"C:\Users\me\rain.xlsx")',
            r'crops = pd.read_csv("data\\crops.csv")',
        ]
    )

    assert describe_mentions(text) == [
        "1 local_file pandas_reader rain.xlsx",
        "2 local_file pandas_reader crops.csv",
    ]


def test_paths_filled_in_when_the_code_runs_name_no_dataset() -> None:
    text = "\n".join(
        [
            'harvest = pd.read_parquet(f"{folder}/{season}.parquet")',
            'parts = dd.read_csv("data/*.csv")',
            'day = pd.read_csv("rain_%s.csv" % day)',
            "crops = pd.read_csv(crops_path)",
        ]
    )

    assert describe_mentions(text) == []


def test_notebook_strings_with_escaped_quotes_are_read() -> None:
    # A notebook's JSON holds the line crops = pd.read_csv("crops.csv") like this.
    text = r'    "crops = pd.read_csv(\"crops.csv\")\n",'

    assert describe_mentions(text) == ["1 local_file pandas_reader crops.csv"]


def test_call_split_over_lines_is_found_at_its_first_line() -> None:
    text = "crops = pd.read_csv(\n    'crops.csv',\n    sep=';',\n)\n"

    assert describe_mentions(text) == ["1 local_file pandas_reader crops.csv"]


def test_hugging_face_loader_names_hub_datasets_but_not_generic_loaders_or_folders() -> None:
    text = "\n".join(
        [
            'reviews = load_dataset("stanfordnlp/imdb", split="train")',
            'glue = datasets.load_dataset("glue", "mrpc")',
            'extra = load_dataset("csv", data_files="extra.csv")',
            'local = load_dataset("./data/reviews")',
        ]
    )

    assert describe_mentions(text) == [
        "1 hub hugging_face_loader stanfordnlp/imdb",
        "2 hub hugging_face_loader glue",
    ]


def test_torchvision_datasets_count_only_in_a_file_that_mentions_torchvision() -> None:
    code = "train = datasets.MNIST('data', train=True, download=True)\n"

    assert describe_mentions("from torchvision import datasets\n" + code) == [
        "2 library torchvision_dataset MNIST",
    ]
    assert describe_mentions(code) == []


def test_torchvision_imports_name_each_dataset_but_not_generic_classes() -> None:
    text = "from torchvision.datasets import CIFAR10 as Cifar, ImageFolder, SVHN\n"

    assert describe_mentions(text) == [
        "1 library torchvision_dataset CIFAR10",
        "1 library torchvision_dataset SVHN",
    ]


def test_kaggle_downloads_name_the_dataset_in_lower_case_without_a_version() -> None:
    text = "\n".join(
        [
            "kaggle datasets download -d Rajanand/rainfall-in-india",
            "!kaggle datasets download atharvaingle/crop-recommendation-dataset --unzip",
            'kagglehub.dataset_download("abhinand05/crop-production-in-india/versions/1")',
        ]
    )

    assert describe_mentions(text) == [
        "1 kaggle kaggle_download rajanand/rainfall-in-india",
        "2 kaggle kaggle_download atharvaingle/crop-recommendation-dataset",
        "3 kaggle kaggle_download abhinand05/crop-production-in-india",
    ]


def test_links_name_kaggle_hugging_face_and_uci_datasets() -> None:
    text = "\n".join(
        [
            "Data: https://www.kaggle.com/datasets/atharvaingle/crop-recommendation-dataset.",
            "[Reports](https://huggingface.co/datasets/example-lab/soil-reports)",
            "See https://archive.ics.uci.edu/dataset/186/wine+quality, version 1.",
        ]
    )

    assert describe_mentions(text) == [
        "1 kaggle dataset_link atharvaingle/crop-recommendation-dataset",
        "2 hub dataset_link example-lab/soil-reports",
        "3 url dataset_link https://archive.ics.uci.edu/dataset/186/wine+quality",
    ]
