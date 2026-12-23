"""Measure the model on fields it has not seen: python -m crop_prediction.evaluate"""

import pandas as pd
from sklearn.model_selection import cross_val_predict

from crop_prediction.dataset import CROP, FEATURES, load_crops
from crop_prediction.model import build_forest

FOLDS = 5


def predict_unseen(crops: pd.DataFrame) -> pd.Series:
    """Predict the crop of each row with a forest trained on the other folds."""
    # For a classifier, scikit-learn gives every fold the same share of each crop.
    predicted = cross_val_predict(build_forest(), crops[FEATURES], crops[CROP], cv=FOLDS)
    return pd.Series(predicted, index=crops.index)


def count_mistakes(actual: pd.Series, predicted: pd.Series) -> pd.Series:
    """Count how often each crop was taken for another one, the most frequent first."""
    pairs = pd.DataFrame({"actual": actual, "predicted": predicted})
    return pairs[pairs["actual"] != pairs["predicted"]].value_counts()


def main() -> None:
    crops = load_crops()
    predicted = predict_unseen(crops)
    print(f"Right for {(predicted == crops[CROP]).mean():.1%} of the fields")
    for (crop, taken_for), count in count_mistakes(crops[CROP], predicted).items():
        print(f"{crop} taken for {taken_for}: {count}")


if __name__ == "__main__":
    main()
