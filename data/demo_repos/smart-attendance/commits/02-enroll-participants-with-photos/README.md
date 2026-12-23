# Smart Attendance

Uses face recognition to sign participants in at TechNova's training courses. A laptop with a
camera stands at the door, so that no paper list has to go around.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## Set it up

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

## Enroll a participant

```bash
python -m smart_attendance.enroll "Asha Menon"
```

The command asks whether the participant agreed, and then takes 40 photos in about 15 seconds. The
participant should look at the camera and move the head a little.

## Photos and privacy

- Only participants who agree to the photos are enrolled.
- The photos stay on the laptop at the door. Git ignores them.

## Test it

```bash
pytest
```

The tests draw their faces, so they need no camera and no photos.

## Status

- [ ] Recognize the participants at the door
- [ ] A page that shows who is here today
