import joblib

from crop_prediction import recommend
from crop_prediction.dataset import CROP, FEATURES
from crop_prediction.model import MODEL_FILE, train_forest


def test_only_crops_that_a_tree_chose_are_recommended(crops):
    rice_field = crops[crops[CROP] == "rice"][FEATURES].iloc[0].to_dict()

    recommended = recommend.recommend_crops(train_forest(crops), rice_field)

    assert recommended.to_dict() == {"rice": 1.0}


def test_a_field_between_two_crops_gets_both(crops):
    needs = crops.groupby(CROP)[FEATURES].mean()
    field_between = needs.loc[["rice", "coffee"]].mean().to_dict()

    recommended = recommend.recommend_crops(train_forest(crops), field_between)

    assert {"rice", "coffee"} <= set(recommended.index)
    assert recommended.is_monotonic_decreasing


def test_the_command_prints_each_crop_with_its_share(crops, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    MODEL_FILE.parent.mkdir()
    joblib.dump(train_forest(crops), MODEL_FILE)
    rice_field = crops[crops[CROP] == "rice"][FEATURES].iloc[0]
    arguments = [f"--{feature}={value}" for feature, value in rice_field.items()]
    monkeypatch.setattr("sys.argv", ["recommend", *arguments])

    recommend.main()

    assert capsys.readouterr().out == "rice: 100% of the trees\n"
