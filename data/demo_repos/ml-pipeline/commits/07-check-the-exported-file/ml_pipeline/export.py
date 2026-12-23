"""Export the network for the farm app: python -m ml_pipeline.export"""

from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf

from ml_pipeline.crops import read_measurements
from ml_pipeline.network import CROP_NAMES_FILE, load_network
from ml_pipeline.prepare import TEST_FILE

EXPORTED_FILE = Path("models/crop_network.tflite")
# TensorFlow Lite rounds a little differently, so tiny differences are fine.
LARGEST_DIFFERENCE = 0.001


def convert_network(network: tf.keras.Model) -> bytes:
    """Give the content of the TensorFlow Lite file for a network."""
    return tf.lite.TFLiteConverter.from_keras_model(network).convert()


def run_exported(exported: bytes, measurements: np.ndarray) -> np.ndarray:
    """Give the probabilities of an exported network, one field at a time as in the app."""
    interpreter = tf.lite.Interpreter(model_content=exported)
    interpreter.allocate_tensors()
    [network_input] = interpreter.get_input_details()
    [network_output] = interpreter.get_output_details()
    probabilities = []
    for field in measurements:
        # The network takes a list of fields, here with one field in it.
        interpreter.set_tensor(network_input["index"], field[np.newaxis])
        interpreter.invoke()
        probabilities.append(interpreter.get_tensor(network_output["index"])[0])
    return np.array(probabilities)


def main() -> None:
    network, _ = load_network()
    exported = convert_network(network)
    measurements = read_measurements(pd.read_csv(TEST_FILE))
    differences = run_exported(exported, measurements) - network.predict(measurements, verbose=0)
    if np.abs(differences).max() > LARGEST_DIFFERENCE:
        raise SystemExit("Not exported: the file gives other probabilities than the network")
    EXPORTED_FILE.write_bytes(exported)
    print(f"The app needs {EXPORTED_FILE} and {CROP_NAMES_FILE}")


if __name__ == "__main__":
    main()
