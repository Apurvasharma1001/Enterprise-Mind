"""Find the faces in a camera picture."""

from pathlib import Path

import cv2
import numpy as np

FACE_SIZE = 96
# Smaller faces belong to people farther away, who may only be passing by.
SMALLEST_FACE = 100

# OpenCV brings this detector along. It finds faces that look towards the camera.
face_detector = cv2.CascadeClassifier(
    str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
)


def cut_out_faces(picture: np.ndarray) -> list[np.ndarray]:
    """Give each face in a color picture as a gray square of FACE_SIZE pixels."""
    gray_picture = cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY)
    squares = face_detector.detectMultiScale(gray_picture, minSize=(SMALLEST_FACE, SMALLEST_FACE))
    return [
        cv2.resize(gray_picture[y : y + side, x : x + side], (FACE_SIZE, FACE_SIZE))
        for x, y, side, _ in squares
    ]
