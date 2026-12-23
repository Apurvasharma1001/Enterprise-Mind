import sys

import pytest

from smart_attendance import forget
from smart_attendance.personal_data import NAMES_FILE, NETWORK_FILE, PHOTOS_FOLDER


@pytest.fixture(autouse=True)
def enroll_two_participants(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in ("Asha Menon", "Dev Khanna"):
        (PHOTOS_FOLDER / name).mkdir(parents=True)
        (PHOTOS_FOLDER / name / "01.png").touch()
    NETWORK_FILE.parent.mkdir()
    NETWORK_FILE.touch()
    NAMES_FILE.touch()


def test_only_the_photos_of_that_participant_are_deleted():
    forget.forget_participant("Asha Menon")

    assert [folder.name for folder in PHOTOS_FOLDER.iterdir()] == ["Dev Khanna"]


def test_the_network_is_deleted_as_well():
    forget.forget_participant("Asha Menon")

    assert not NETWORK_FILE.exists()
    assert not NAMES_FILE.exists()


@pytest.mark.parametrize("name", ["Kiran Bose", "..", "."])
def test_a_name_without_photos_deletes_nothing(name, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["forget", name])

    with pytest.raises(SystemExit):
        forget.main()

    assert len(list(PHOTOS_FOLDER.glob("*/01.png"))) == 2
    assert NETWORK_FILE.exists()
