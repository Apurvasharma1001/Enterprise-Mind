"""Sign participants in when they come to the camera: python -m smart_attendance.door"""

from datetime import datetime

from smart_attendance.attendance import sign_in
from smart_attendance.camera import read_pictures
from smart_attendance.faces import cut_out_faces
from smart_attendance.network import load_network, recognize_face
from smart_attendance.personal_data import NETWORK_FILE


def main() -> None:
    if not NETWORK_FILE.exists():
        raise SystemExit("There is no network yet. Run: python -m smart_attendance.train")
    network, names = load_network()
    print("Ready to sign participants in")
    for picture in read_pictures():
        for face in cut_out_faces(picture):
            name = recognize_face(network, names, face)
            if sign_in(name, datetime.now()):
                print(f"{name} is here")


if __name__ == "__main__":
    main()
