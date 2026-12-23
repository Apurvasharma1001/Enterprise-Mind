"""Recommend crops for one field: python -m crop_prediction.recommend --help"""

import argparse

import joblib
import pandas as pd

from crop_prediction.dataset import FEATURES
from crop_prediction.model import MODEL_FILE, CropModel, describe_unseen_values

MOST_CROPS = 3


def recommend_crops(model: CropModel, field: dict[str, float]) -> pd.Series:
    """Give the crops that most trees chose for a field, with each crop's share of the trees."""
    # Each tree is grown until its leaves hold a single crop, so it gives that crop all of its
    # probability, and the average over the trees is the share of trees that chose the crop.
    [shares] = model.forest.predict_proba(pd.DataFrame([field], columns=FEATURES))
    crops = pd.Series(shares, index=model.forest.classes_).nlargest(MOST_CROPS)
    return crops[crops > 0]


def read_field() -> dict[str, float]:
    """Read the measurements of a field from the command line."""
    parser = argparse.ArgumentParser(description="Recommend crops for one field.")
    for feature in FEATURES:
        parser.add_argument(f"--{feature}", type=float, required=True)
    return vars(parser.parse_args())


def main() -> None:
    field = read_field()
    model = joblib.load(MODEL_FILE)
    for warning in describe_unseen_values(model, field):
        print(f"Warning: {warning}")
    for crop, share in recommend_crops(model, field).items():
        print(f"{crop}: {share:.0%} of the trees")


if __name__ == "__main__":
    main()
