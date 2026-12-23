# Smart Attendance

Uses face recognition to sign participants in at TechNova's training courses. A laptop with a
camera stands at the door, so that no paper list has to go around.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## Set it up

It needs a camera and Python 3.11, the last version of Python that TensorFlow 2.12 works with.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

## Enroll a participant

```bash
python -m smart_attendance.enroll "Asha Menon"
```

The command asks whether the participant agreed, and then takes 40 photos in about 15 seconds. The
participant should look at the camera and move the head a little.

When everybody is enrolled, train the network on all of the photos:

```bash
python -m smart_attendance.train
```

This keeps a fifth of the photos for measuring the network. They were taken within the same few
seconds as the others, so expect more mistakes at the door than `val_accuracy` suggests.

## Use it at the door

Run these two side by side:

```bash
python -m smart_attendance.door
flask --app smart_attendance.page run
```

The first one signs every participant in who comes to the camera, once a day. The second one shows
who is here today, on a page at http://127.0.0.1:5000. Stop them with Ctrl+C.

## How it decides

1. OpenCV finds the faces in a camera picture and cuts them out.
2. A small TensorFlow network gives a probability for each participant.
3. A participant is signed in after five pictures in a row, each with a probability of at least 90%.

The network knows only the participants, and some visitors get a high probability too. Until that
is solved (#6), somebody has to look at the list after each course.

## Photos and privacy

- Only participants who agree to the photos are enrolled. The others type their name on the page.
- The photos, the network that learned from them and the attendance stay on the laptop at the
  door. Git ignores all three.

This deletes the photos of a participant, and the network that learned from them:

```bash
python -m smart_attendance.forget "Asha Menon"
```

Train the network again afterwards.

## Test it

```bash
pytest
```

The tests draw their faces, so they need no camera and no photos.

## Status

- [x] Recognize the participants at the door
- [x] A page that shows who is here today
- [x] Sign in without photos
- [x] Delete the photos of a participant who asks for it
- [ ] Tell visitors from participants (#6)
- [ ] A newer TensorFlow (#7)
- [ ] A list of the attendance for the course office (#8)
