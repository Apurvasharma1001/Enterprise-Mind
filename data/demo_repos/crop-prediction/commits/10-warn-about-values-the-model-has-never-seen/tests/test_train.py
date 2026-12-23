import joblib

from crop_prediction import train
from crop_prediction.model import MODEL_FILE


def test_training_saves_a_model_of_every_crop_in_the_data(crops, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    crops.to_csv("data/Crop_recommendation.csv", index=False)

    train.main()

    assert joblib.load(MODEL_FILE).forest.classes_.tolist() == ["chickpea", "coffee", "rice"]
