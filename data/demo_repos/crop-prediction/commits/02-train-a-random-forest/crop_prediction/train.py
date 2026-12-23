"""Train the crop model and save it: python -m crop_prediction.train"""

import joblib

from crop_prediction.dataset import load_crops
from crop_prediction.model import MODEL_FILE, train_forest


def main() -> None:
    forest = train_forest(load_crops())
    MODEL_FILE.parent.mkdir(exist_ok=True)
    joblib.dump(forest, MODEL_FILE)
    print(f"Saved a model of {len(forest.classes_)} crops as {MODEL_FILE}")


if __name__ == "__main__":
    main()
