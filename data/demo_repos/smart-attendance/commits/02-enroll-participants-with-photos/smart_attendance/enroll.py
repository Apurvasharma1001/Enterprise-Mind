"""Take photos of a participant for the network: python -m smart_attendance.enroll NAME"""

import argparse
from itertools import islice

import cv2

from smart_attendance.camera import read_pictures
from smart_attendance.faces import cut_out_faces
from smart_attendance.personal_data import PHOTOS_FOLDER

PHOTO_COUNT = 40
# A camera gives about 30 pictures a second. Taking every tenth leaves time to move the head.
PICTURE_STEP = 10


def take_photos(name: str) -> None:
    """Save the photos of a participant, who must not have any yet."""
    folder = PHOTOS_FOLDER / name
    folder.mkdir(parents=True)
    photo_count = 0
    for picture in islice(read_pictures(), 0, None, PICTURE_STEP):
        faces = cut_out_faces(picture)
        # A second face could belong to somebody who did not agree to photos.
        if len(faces) == 1:
            photo_count += 1
            cv2.imwrite(str(folder / f"{photo_count:02}.png"), faces[0])
        if photo_count == PHOTO_COUNT:
            break


def main() -> None:
    parser = argparse.ArgumentParser(description="Take photos of a participant for the network")
    parser.add_argument("name")
    name = parser.parse_args().name
    if (PHOTOS_FOLDER / name).exists():
        raise SystemExit(f"{name} has photos already.")
    if input(f"Did {name} agree to the photos? (yes/no) ") != "yes":
        raise SystemExit("No photos were taken.")
    take_photos(name)
    print(f"Saved {PHOTO_COUNT} photos of {name}")


if __name__ == "__main__":
    main()
