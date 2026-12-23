"""The crop model: a random forest that learns which crops suit which fields."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestClassifier

from crop_prediction.dataset import CROP, FEATURES

MODEL_FILE = Path("models/crop_model.joblib")


@dataclass(frozen=True)
class CropModel:
    """A trained forest, with the range of each measurement in the data it learned from."""

    forest: RandomForestClassifier
    # One column per measurement, with its lowest value in the row "min" and its highest in "max".
    ranges: pd.DataFrame


def build_forest() -> RandomForestClassifier:
    """Make an untrained forest."""
    # A tree compares each measurement only with itself, so pH and rainfall need no scaling. The
    # fixed seed makes two trainings on the same data give the same forest.
    return RandomForestClassifier(n_estimators=200, random_state=0)


def train_model(crops: pd.DataFrame) -> CropModel:
    """Fit a forest to every row of the crop data."""
    forest = build_forest().fit(crops[FEATURES], crops[CROP])
    return CropModel(forest, crops[FEATURES].agg(["min", "max"]))


def describe_unseen_values(model: CropModel, field: dict[str, float]) -> list[str]:
    """Describe each measurement of a field that lies outside the data the model learned from."""
    # A forest answers for any numbers, so nothing in its answer shows that it is guessing.
    return [
        f"{feature} is {field[feature]:g}, but the model only knows {lowest:g} to {highest:g}"
        for feature, (lowest, highest) in model.ranges.items()
        if not lowest <= field[feature] <= highest
    ]
