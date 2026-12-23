"""Train the crop model and save it: python -m crop_prediction.train"""

import joblib

from crop_prediction.dataset import load_crops
from crop_prediction.model import MODEL_FILE, train_model


def main() -> None:
    model = train_model(load_crops())
    MODEL_FILE.parent.mkdir(exist_ok=True)
    joblib.dump(model, MODEL_FILE)
    print(f"Saved a model of {len(model.forest.classes_)} crops as {MODEL_FILE}")


if __name__ == "__main__":
    main()
