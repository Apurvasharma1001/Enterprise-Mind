from crop_prediction.dataset import CROP, FEATURES
from crop_prediction.model import train_forest


def test_a_field_gets_the_crop_of_similar_fields(crops):
    rice_field = crops[crops[CROP] == "rice"][FEATURES].head(1)

    assert train_forest(crops).predict(rice_field).tolist() == ["rice"]


def test_training_twice_gives_the_same_forest(crops):
    first, second = train_forest(crops), train_forest(crops)

    fields = crops[FEATURES]
    assert (first.predict_proba(fields) == second.predict_proba(fields)).all()
