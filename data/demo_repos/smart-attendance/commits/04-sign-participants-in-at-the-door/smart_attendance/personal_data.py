"""Where the laptop at the door keeps personal data. Git ignores all of these paths."""

from pathlib import Path

# One folder per participant, with the participant's name.
PHOTOS_FOLDER = Path("photos")
# The network has learned the faces in the photos, so it is personal data as well.
NETWORK_FILE = Path("models/participants.h5")
# The network answers with a probability per participant, in the order of this list.
NAMES_FILE = Path("models/participants.txt")
ATTENDANCE_FILE = Path("attendance.db")
