"""The pictures of the camera at the door."""

from collections.abc import Iterator

import cv2
import numpy as np


class NoPictureError(Exception):
    """The camera gave no picture."""


def read_pictures() -> Iterator[np.ndarray]:
    """Give one color picture after the other, for as long as the caller wants more."""
    camera = cv2.VideoCapture(0)
    try:
        while True:
            answered, picture = camera.read()
            if not answered:
                raise NoPictureError("Is the camera connected, and does no other program use it?")
            yield picture
    finally:
        camera.release()
