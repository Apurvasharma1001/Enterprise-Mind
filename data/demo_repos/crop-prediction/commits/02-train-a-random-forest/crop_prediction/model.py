"""The crop model: a random forest that learns which crops suit which fields."""

from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestClassifier

from crop_prediction.dataset import CROP, FEATURES

MODEL_FILE = Path("models/crop_model.joblib")


def build_forest() -> RandomForestClassifier:
    """Make an untrained forest."""
    # A tree compares each measurement only with itself, so pH and rainfall need no scaling. The
    # fixed seed makes two trainings on the same data give the same forest.
    return RandomForestClassifier(n_estimators=200, random_state=0)


def train_forest(crops: pd.DataFrame) -> RandomForestClassifier:
    """Fit a forest to every row of the crop data."""
    return build_forest().fit(crops[FEATURES], crops[CROP])
