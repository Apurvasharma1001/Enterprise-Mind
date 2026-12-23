import pandas as pd

from ml_pipeline.scores import measure_each_crop


def test_crops_are_listed_from_the_worst_to_the_best():
    actual = pd.Series(["rice", "rice", "coffee", "maize"])
    predicted = pd.Series(["rice", "maize", "rice", "maize"])

    scores = measure_each_crop(actual, predicted)

    assert list(scores.items()) == [("coffee", 0.0), ("rice", 0.5), ("maize", 1.0)]
