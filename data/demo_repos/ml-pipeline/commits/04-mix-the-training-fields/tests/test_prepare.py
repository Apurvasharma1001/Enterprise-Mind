import pandas as pd

from ml_pipeline import prepare
from ml_pipeline.crops import CROP


def test_a_fifth_of_every_crop_is_set_aside_for_testing(crops):
    _, test_fields = prepare.split_fields(crops)

    assert test_fields[CROP].value_counts().to_dict() == {"rice": 4, "maize": 4, "coffee": 4}


def test_every_field_is_in_one_of_the_two_parts(crops):
    training_fields, test_fields = prepare.split_fields(crops)

    assert sorted([*training_fields.index, *test_fields.index]) == crops.index.tolist()


def test_the_last_fifth_of_the_training_fields_has_every_crop(crops):
    training_fields, _ = prepare.split_fields(crops)

    last_fifth = training_fields.tail(len(training_fields) // 5)

    assert set(last_fifth[CROP]) == set(crops[CROP])


def test_both_parts_are_saved(crops, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(prepare, "download_crops", lambda: crops)

    prepare.main()

    assert len(pd.read_csv(prepare.TRAINING_FILE)) == 48
    assert len(pd.read_csv(prepare.TEST_FILE)) == 12
