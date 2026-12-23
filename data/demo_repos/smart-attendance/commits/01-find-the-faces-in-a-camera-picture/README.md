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

## Test it

```bash
pytest
```

The tests draw their faces, so they need no camera and no photos.

## Status

- [ ] Recognize the participants at the door
- [ ] A page that shows who is here today
