import pandas as pd

from crop_prediction.dataset import CROP, FEATURES
from crop_prediction.evaluate import count_mistakes, predict_unseen
from crop_prediction.model import build_forest


def test_a_field_is_predicted_by_a_forest_that_has_not_seen_it(crops):
    # The first rice field is labelled as coffee by mistake. A forest that has seen it repeats the
    # mistake, and one that has not goes by the other rice fields.
    crops.loc[0, CROP] = "coffee"
    forest_that_saw_it = build_forest().fit(crops[FEATURES], crops[CROP])

    assert forest_that_saw_it.predict(crops[FEATURES].head(1)).tolist() == ["coffee"]
    assert predict_unseen(crops).iloc[0] == "rice"


def test_mistakes_are_counted_per_pair_of_crops():
    actual = pd.Series(["jute", "rice", "jute", "maize"])
    predicted = pd.Series(["rice", "jute", "rice", "maize"])

    assert count_mistakes(actual, predicted).to_dict() == {("jute", "rice"): 2, ("rice", "jute"): 1}
