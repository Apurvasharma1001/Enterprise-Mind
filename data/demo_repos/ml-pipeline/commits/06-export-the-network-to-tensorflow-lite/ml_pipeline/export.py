"""Export the network for the farm app: python -m ml_pipeline.export"""

from pathlib import Path

import tensorflow as tf

from ml_pipeline.network import CROP_NAMES_FILE, load_network

EXPORTED_FILE = Path("models/crop_network.tflite")


def convert_network(network: tf.keras.Model) -> bytes:
    """Give the content of the TensorFlow Lite file for a network."""
    return tf.lite.TFLiteConverter.from_keras_model(network).convert()


def main() -> None:
    network, _ = load_network()
    EXPORTED_FILE.write_bytes(convert_network(network))
    print(f"The app needs {EXPORTED_FILE} and {CROP_NAMES_FILE}")


if __name__ == "__main__":
    main()
