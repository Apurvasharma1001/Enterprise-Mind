import sys
from itertools import chain, repeat

import cv2
import pytest

from smart_attendance import enroll
from smart_attendance.faces import cut_out_faces
from smart_attendance.personal_data import PHOTOS_FOLDER


@pytest.fixture(autouse=True)
def start_in_an_empty_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def test_the_photos_are_saved_under_the_name(one_face, monkeypatch):
    monkeypatch.setattr(enroll, "read_pictures", lambda: repeat(one_face))

    enroll.take_photos("Asha Menon")

    assert len(list((PHOTOS_FOLDER / "Asha Menon").iterdir())) == enroll.PHOTO_COUNT


def test_no_photo_is_taken_while_two_people_are_in_the_picture(one_face, two_faces, monkeypatch):
    monkeypatch.setattr(enroll, "read_pictures", lambda: chain([two_faces] * 50, repeat(one_face)))

    enroll.take_photos("Asha Menon")

    first_photo = cv2.imread(str(PHOTOS_FOLDER / "Asha Menon" / "01.png"), cv2.IMREAD_GRAYSCALE)
    assert (first_photo == cut_out_faces(one_face)[0]).all()


def test_a_participant_who_does_not_agree_is_not_enrolled(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["enroll", "Asha Menon"])
    monkeypatch.setattr("builtins.input", lambda _: "no")

    with pytest.raises(SystemExit):
        enroll.main()

    assert not PHOTOS_FOLDER.exists()


def test_a_participant_with_photos_is_not_enrolled_again(monkeypatch):
    (PHOTOS_FOLDER / "Asha Menon").mkdir(parents=True)
    monkeypatch.setattr(sys, "argv", ["enroll", "Asha Menon"])

    with pytest.raises(SystemExit, match="has photos already"):
        enroll.main()
