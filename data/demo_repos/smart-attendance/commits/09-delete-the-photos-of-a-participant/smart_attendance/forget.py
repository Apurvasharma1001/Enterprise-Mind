"""Delete the photos of a participant: python -m smart_attendance.forget NAME"""

import argparse
import shutil

from smart_attendance.personal_data import NAMES_FILE, NETWORK_FILE, PHOTOS_FOLDER


def forget_participant(name: str) -> None:
    """Delete a participant's photos, and the network that has learned from them."""
    shutil.rmtree(PHOTOS_FOLDER / name)
    NETWORK_FILE.unlink(missing_ok=True)
    NAMES_FILE.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Delete the photos of a participant")
    # Only a name from this list is accepted. A name such as ".." would delete other folders.
    enrolled = sorted(folder.name for folder in PHOTOS_FOLDER.glob("*"))
    parser.add_argument("name", choices=enrolled)
    name = parser.parse_args().name
    forget_participant(name)
    print(f"Deleted the photos of {name}. Now run: python -m smart_attendance.train")


if __name__ == "__main__":
    main()
