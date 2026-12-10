import shutil
from pathlib import Path

from app.analysis.dataset_detector import (
    MAX_SEARCHED_FILE_BYTES,
    DetectedDataset,
    detect_datasets,
)
from tests.git_repositories import write_file

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "datasets"


def copy_fixture(fixture_name: str, file_path: Path) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURES / fixture_name, file_path)


def describe_datasets(datasets: list[DetectedDataset]) -> list[str]:
    # One "path[:line] kind rule name" string per dataset, so a test reads like a list of
    # findings. A data file, an LFS pointer or a .dvc file has no line.
    descriptions = []
    for dataset in datasets:
        location = dataset.evidence_path
        if dataset.evidence_line is not None:
            location += f":{dataset.evidence_line}"
        descriptions.append(f"{location} {dataset.kind} {dataset.detection_rule} {dataset.name}")
    return descriptions


def test_data_files_count_by_extension_and_json_only_in_a_data_folder(tmp_path: Path) -> None:
    paths = [
        "Crop_recommendation.csv",
        "Dataset/yields.JSON",
        "config/settings.json",
        "data/rainfall.xlsx",
        "package.json",
        "results/scores.parquet",
    ]
    for path in paths:
        write_file(tmp_path / path, "season,district,yield\n")

    assert describe_datasets(detect_datasets(tmp_path, paths)) == [
        "Crop_recommendation.csv local_file data_file Crop_recommendation.csv",
        "Dataset/yields.JSON local_file data_file yields.JSON",
        "data/rainfall.xlsx local_file data_file rainfall.xlsx",
        "results/scores.parquet local_file data_file scores.parquet",
    ]


def test_lfs_pointer_and_dvc_file_stand_for_data_kept_outside_git(tmp_path: Path) -> None:
    copy_fixture("lfs-pointer.fixture", tmp_path / "data" / "harvest.csv")
    write_file(tmp_path / "data" / "soil.csv.dvc", "outs:\n- path: soil.csv\n")
    paths = ["data/harvest.csv", "data/soil.csv.dvc"]

    assert describe_datasets(detect_datasets(tmp_path, paths)) == [
        "data/harvest.csv local_file git_lfs_pointer harvest.csv",
        "data/soil.csv.dvc local_file dvc_file soil.csv",
    ]


def test_code_notebooks_scripts_and_readmes_name_datasets_at_their_lines(tmp_path: Path) -> None:
    fixture_of_path = {
        "README.md": "README.md.fixture",
        "notebooks/explore.ipynb": "explore.ipynb.fixture",
        "scripts/download_data.sh": "download_data.sh.fixture",
        "src/train_model.py": "train_model.py.fixture",
    }
    for path, fixture_name in fixture_of_path.items():
        copy_fixture(fixture_name, tmp_path / path)

    # The notebook's download command and the README's load_dataset call name a dataset that a
    # link names earlier in the same file, so neither adds a second record.
    assert describe_datasets(detect_datasets(tmp_path, list(fixture_of_path))) == [
        "README.md:7 kaggle dataset_link atharvaingle/crop-recommendation-dataset",
        "README.md:8 hub dataset_link example-lab/soil-reports",
        "README.md:17 url dataset_link https://archive.ics.uci.edu/dataset/186/wine+quality",
        "notebooks/explore.ipynb:8 kaggle dataset_link atharvaingle/crop-recommendation-dataset",
        "notebooks/explore.ipynb:20 local_file pandas_reader Crop_recommendation.csv",
        "scripts/download_data.sh:5 kaggle kaggle_download rajanand/rainfall-in-india",
        "scripts/download_data.sh:8 kaggle kaggle_download abhinand05/crop-production-in-india",
        "src/train_model.py:8 local_file pandas_reader crops.csv",
        "src/train_model.py:9 local_file pandas_reader rainfall.xlsx",
        "src/train_model.py:12 url pandas_reader https://example.org/open-data/mandi-prices.csv",
        "src/train_model.py:16 library torchvision_dataset MNIST",
    ]


def test_dataset_is_kept_once_per_evidence_file_at_its_first_line(tmp_path: Path) -> None:
    write_file(
        tmp_path / "train.py",
        'crops = pd.read_csv("crops.csv")\nmore = pd.read_csv("data/crops.csv")\n',
    )
    write_file(tmp_path / "evaluate.py", 'crops = pd.read_csv("../crops.csv")\n')

    assert describe_datasets(detect_datasets(tmp_path, ["train.py", "evaluate.py"])) == [
        "evaluate.py:1 local_file pandas_reader crops.csv",
        "train.py:1 local_file pandas_reader crops.csv",
    ]


def test_only_code_notebooks_scripts_and_documents_are_searched(tmp_path: Path) -> None:
    paths = ["README.txt", "app.js", "guide.rst", "notes.txt"]
    for path in paths:
        write_file(tmp_path / path, "Crops: https://www.kaggle.com/datasets/owner/crops\n")

    assert describe_datasets(detect_datasets(tmp_path, paths)) == [
        "README.txt:1 kaggle dataset_link owner/crops",
        "guide.rst:1 kaggle dataset_link owner/crops",
    ]


def test_calls_and_commands_on_comment_lines_do_not_count_but_links_do(tmp_path: Path) -> None:
    copy_fixture("prepare_data.py.fixture", tmp_path / "src" / "prepare_data.py")
    write_file(
        tmp_path / "scripts" / "get_data.sh",
        "# kaggle datasets download rajanand/rainfall-in-india\n"
        "kaggle datasets download abhinand05/crop-production-in-india\n",
    )
    paths = ["scripts/get_data.sh", "src/prepare_data.py"]

    assert describe_datasets(detect_datasets(tmp_path, paths)) == [
        "scripts/get_data.sh:2 kaggle kaggle_download abhinand05/crop-production-in-india",
        "src/prepare_data.py:6 kaggle dataset_link atharvaingle/crop-recommendation-dataset",
        "src/prepare_data.py:7 local_file pandas_reader crops.csv",
        "src/prepare_data.py:10 local_file pandas_reader soil.xlsx",
    ]


def test_documents_other_than_readmes_count_only_dataset_links(tmp_path: Path) -> None:
    copy_fixture("design_notes.md.fixture", tmp_path / "docs" / "loader_design.md")
    copy_fixture("design_notes.md.fixture", tmp_path / "data" / "README.md")
    paths = ["data/README.md", "docs/loader_design.md"]

    assert describe_datasets(detect_datasets(tmp_path, paths)) == [
        "data/README.md:3 local_file pandas_reader crops.csv",
        "data/README.md:6 kaggle dataset_link rajanand/rainfall-in-india",
        "docs/loader_design.md:6 kaggle dataset_link rajanand/rainfall-in-india",
    ]


def test_files_over_the_search_limit_are_not_read(tmp_path: Path) -> None:
    line = 'crops = pd.read_csv("crops.csv")\n'
    write_file(tmp_path / "small.ipynb", line)
    write_file(tmp_path / "large.ipynb", line + "#" * MAX_SEARCHED_FILE_BYTES)

    assert describe_datasets(detect_datasets(tmp_path, ["large.ipynb", "small.ipynb"])) == [
        "small.ipynb:1 local_file pandas_reader crops.csv",
    ]
