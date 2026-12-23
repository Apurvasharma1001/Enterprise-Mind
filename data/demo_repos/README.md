# Demo repository stories

Each folder here is the story of one repository in the GitHub organization `technova-demo`: its files, its history, its issues and its releases, written by hand so that the demo questions have known answers (SRS D-19, D-47, D-49). The people are the made-up ones in `data/seed/hierarchy.toml`, and TechNova is fictional.

From the backend folder, `scripts.publish_demo_repos` checks a story, builds its history with git and publishes it:

```bash
uv run python -m scripts.publish_demo_repos ../data/demo_repos/payment-service
```

It needs `DEMO_GITHUB_TOKEN` in `.env` (see the main README). It takes several stories at once and checks every one of them before it sends anything. It publishes a repository once and refuses one that already exists; to change a published story, delete its repository on GitHub and publish it again.

`.gitattributes` marks this folder vendored, so GitHub's language statistics and EnterpriseMind's analysis of this repository both leave the stories out (SRS D-48).

## Format

```text
payment-service/            named after the repository
  repository.toml           description, topics, milestones, issues, pull requests, releases
  commits/
    01-start-the-service/
      commit.toml           author, date and message; branch, merge, tag and deleted if needed
      README.md             each file the commit adds or changes, in full
      app/main.py
    02-accept-capture-callbacks/
    ...
```

The script lists every broken rule before it sends anything, and `backend/tests/unit/test_demo_story.py` checks every story here:

- Commit folders are taken in name order, so their names start with a two-digit number, and their dates rise in that order. A date has a time zone, such as `2026-08-10T10:15:00+05:30`.
- `author` is a commit email of someone in the seed hierarchy.
- A commit is on `main` unless it names a `branch`. A branch starts from `main` and ends with a commit on `main` that names it in `merge`, changes no files and has the message GitHub writes for the merged pull request, such as `Merge pull request #7 from technova-demo/migrate-to-postgresql`.
- `deleted` lists the paths a commit removes; `tag` tags the commit.
- Issues are numbered from 1, then come the pull requests, one per merge, in merge order.
- `#N` in a message or a body names one of the story's issues or pull requests, and a closing keyword such as `Fixes #5` never names an issue the story leaves open.
- Labels are GitHub's default ones, Python files compile, TOML files, JSON files and notebooks parse, and nothing goes under `.github/workflows/`.
- A story has no `.gitattributes`, because the file would also apply to the copy of the story in this repository.
- A story's `.gitignore` leaves the story's own files alone. This shows when the history is built, which `backend/tests/integration/test_demo_history.py` does for every story here: git refuses an ignored file, and the script stops before it sends anything about that story.

Only commits and tags carry the story's dates. GitHub dates issues, pull requests, milestones and releases when the script creates them, and shows the day of publishing as the last push. An answer about activity therefore goes by the last commit (SRS D-50).

## The stories

| Story | Team | History | Questions of SRS Appendix A |
| --- | --- | --- | --- |
| [payment-service](#payment-service) | Payments | 19 commits, August to December 2026 | 2, 4, 12, 13 |
| [auth-service](#auth-service) | Platform | 12 commits, March to September 2026 | 5, 7 |
| [inventory-api](#inventory-api) | Platform | 12 commits, September to December 2026 | 3 |
| [crop-prediction](#crop-prediction) | Analytics | 13 commits, May to December 2026 | 6, 9 |
| [ml-pipeline](#ml-pipeline) | Machine Learning | 12 commits, July to December 2026 | 5, 8, 9, 10 |
| [smart-attendance](#smart-attendance) | Machine Learning | 10 commits, March to July 2026 | 1, 8, 11, 14 |

Each story is linked to a project of its own in `data/seed/projects.toml`, with the project's members and what they declare about it (SRS D-51). The table of each story below lists what EnterpriseMind should find once the repository is published and synced. The data files in the stories are made up, and real datasets are only linked.

## Payment Service

A FastAPI service of the Payments team that records card payments for the TechNova web shop. It starts on MongoDB in August 2026. A refund saved while its payment still showed captured (issue 2) and a settlement report that was hard to change (issue 3) lead to the question in issue 4 and to `docs/adr/0001-move-payments-to-postgresql.md`. The move happens on the branch `migrate-to-postgresql`, merged as pull request 7 on 30 October; MongoDB is removed in November and v1.0.0 follows. Work on the two v1.1 issues starts in December.

| Question | Answer in the story |
| --- | --- |
| Who works on it? | Vikram Singh (9 commits) and Priya Nair (7) of Payments, Rohan Das (2) of Platform, and Kavya Iyer (1, the merge), who supervises both teams |
| What does it use? | From its manifests: FastAPI, SQLAlchemy, Alembic, psycopg and PostgreSQL, uvicorn, pydantic-settings, pytest, httpx, and Python from the Dockerfile; GitHub's language statistics add the languages it detects. MongoDB appears only in the history. |
| Why did it move from MongoDB to PostgreSQL? | Issues 2, 3 and 4, ADR 0001, pull request 7 and the commit messages on its branch |
| How far along is it? | 2 of 3 milestones and 4 of 6 issues closed, 4 of 6 README checklist items done, latest release v1.0.0 |
| What changed recently? | Idempotency keys (2 December, part of issue 5) and retried captures for provider callbacks (4 December, part of issue 6) |
| Which datasets does it use? | None |

## Auth Service

A FastAPI service of the Platform team that logs users in to TechNova's services. It starts in March 2026 with Argon2 password hashes and JWT access tokens. Refresh tokens in Redis follow on the branch `refresh-tokens`, merged as pull request 5, and v1.0.0 comes out in May. In July somebody guesses passwords for a staff account (issue 3), so the branch `login-lockout` locks an email after repeated failed logins, merged as pull request 6. The Argon2 cost goes up in August, and v1.1.0 in September finishes the project.

| Question | Answer in the story |
| --- | --- |
| Who works on it? | Rohan Das (5 commits) and Aditi Rao (5) of Platform, and Kavya Iyer (2, the merges), who supervises the team |
| What does it use? | From its manifests: FastAPI, SQLAlchemy, psycopg and PostgreSQL, Redis, argon2-cffi, PyJWT, uvicorn, pydantic-settings, pytest, httpx, fakeredis, and Python from the Dockerfile |
| Which files handle user login? | `app/login.py` checks the lockout and the password, and `app/main.py` holds `POST /login`. They use `app/login_attempts.py`, `app/passwords.py`, `app/refresh_tokens.py` and `app/tokens.py`. The tests are `tests/test_login.py` and `tests/test_login_attempts.py`. |
| Which contributors have strong evidence of relevant technical experience with FastAPI? | Aditi Rao (4 commits that change files importing FastAPI) and Rohan Das (3); in the Payment Service, Priya Nair (5) and Vikram Singh (3). Rohan's two commits in the Payment Service change no such file. |
| How far along is it? | Finished: 2 of 2 milestones and 4 of 4 issues closed, 6 of 6 README checklist items done, latest release v1.1.0 |
| Which datasets does it use? | None |

## Inventory API

A TypeScript service of the Platform team that keeps the web shop's stock levels per warehouse. PostgreSQL holds them, and Redis caches them for the product pages. v0.1.0 comes out in October 2026. The next milestone adds reservations: Aditi Rao holds stock at checkout on the branch `reservations` (pull request 7), and Vikram Singh of Payments lets the end of a payment confirm or release it on the branch `confirm-reservations` (pull request 8). Two issues of that milestone are still open.

| Question | Answer in the story |
| --- | --- |
| Who works on it? | Rohan Das (5 commits) and Aditi Rao (5) of Platform, with one merge each, and Vikram Singh (2) of Payments |
| What technologies does it use? | From its manifests: TypeScript, Node.js, Express, PostgreSQL through pg, Redis through ioredis, and Jest, ts-jest, supertest, ioredis-mock, Prettier and type packages for development |
| Can Vikram Singh ask about it? | No, the answer is the neutral reply. Vikram wrote two of its commits but is not in the Platform team, and access follows teams, not who wrote the code. |
| How far along is it? | 1 of 2 milestones and 4 of 6 issues closed, 4 of 6 README checklist items done, latest release v0.1.0 |
| What changed recently? | Reservations can be confirmed or released (pull request 8, merged on 1 December), and the service stops cleanly with its container (9 December) |
| Which datasets does it use? | None |

## Crop Prediction

The Analytics team's model that recommends crops for a field from its soil and weather. Karan Malhotra writes it from May 2026; Rahul Verma, who supervises the team, merges and releases it. A random forest learns from a Kaggle dataset. A Streamlit page for field officers comes on the branch `web-page`, merged as pull request 7. The branch `paddy-yield`, merged as pull request 8, explores a UCI dataset for a yield estimate that does not exist yet (issue 5).

| Question | Answer in the story |
| --- | --- |
| Who works on it? | Karan Malhotra (8 commits) of Analytics and Rahul Verma (5, two of them merges) |
| What does it use? | From its requirements files: pandas, scikit-learn 1.9.0, joblib and Streamlit, and pytest, JupyterLab, matplotlib and kaggle for development |
| Which datasets does it use? | On Kaggle, `atharvaingle/crop-recommendation-dataset` (`README.md` line 31, `scripts/download_data.sh` line 6, `notebooks/explore_crops.ipynb` line 10), read as `Crop_recommendation.csv` (`crop_prediction/dataset.py` line 14, `notebooks/explore_crops.ipynb` line 23). At UCI, the paddy dataset (`README.md` line 50, `notebooks/paddy_yield.ipynb` line 10), read as `paddydataset.csv` (`notebooks/paddy_yield.ipynb` line 22). In the repository, `data/farm_rainfall.csv` (`crop_prediction/rainfall.py` line 8). |
| Is any other team using the same dataset? | The Machine Learning team uses the same Kaggle dataset in ml-pipeline. Only Nisha Kapoor, who heads Data Science, and Meera Krishnan can see both teams; everybody in one of the teams, supervisors included, learns nothing about the other. |
| How far along is it? | 2 of 3 milestones and 4 of 6 issues closed, 5 of 7 README checklist items done, latest release v0.2.0 |

## ML Pipeline

The Machine Learning team's pipeline that trains a small network to recommend crops in the farm app without a connection. Ananya Gupta starts it in July 2026; Sneha Pillai, who supervises the team, merges the pull requests and fixes the training when it goes wrong. TensorFlow stays at 2.17, because the app's TensorFlow Lite library ends with that version. The branch `tflite-export`, merged as pull request 7 for v0.1.0, exports the network for the app. The branch `soil-lab-results`, merged as pull request 8, measures it on fields of the soil lab, whose results DVC keeps outside git. There is no README, and issue 6 asks for one.

| Question | Answer in the story |
| --- | --- |
| Who works on it? | Ananya Gupta (7 commits) of Machine Learning and Sneha Pillai (5, two of them merges) |
| What does it use? | From the Poetry tables of its `pyproject.toml`: TensorFlow, keras, pandas, kagglehub, dvc and pytest |
| Which Python files does it have? | 12: `__init__.py`, `__main__.py`, `crops.py`, `evaluate.py`, `export.py`, `network.py`, `prepare.py`, `scores.py` and `train.py` in `ml_pipeline/`, and `conftest.py`, `test_prepare.py` and `test_scores.py` in `tests/` |
| Which projects depend on TensorFlow, and which versions? | This one (`~2.17.1` in `pyproject.toml`) and smart-attendance (`==2.12.1` in `requirements.txt`) |
| Which datasets does it use? | On Kaggle, `atharvaingle/crop-recommendation-dataset` (`ml_pipeline/crops.py` line 15), which Crop Prediction uses too. Outside git, `soil_lab_results.csv` (`data/soil_lab_results.csv.dvc`, `ml_pipeline/evaluate.py` line 26). |
| Which projects have no README or setup instructions? | This one. The team's other project, smart-attendance, has both. |
| How far along is it? | 1 of 2 milestones and 4 of 6 issues closed, no README checklist, latest release v0.1.0 |

## Smart Attendance

A laptop at the door of TechNova's training courses that signs participants in with face recognition. OpenCV finds the faces, and a small TensorFlow network names them. Ananya Gupta writes every commit, straight to main, and releases v0.1.0 in April and v0.2.0 in June 2026. After that the ML pipeline begins, and v1.0 is left with three open issues. The story holds no photos: its tests draw their faces.

| Question | Answer in the story |
| --- | --- |
| Is it still active? When was it last updated? | The last commit is from 9 July 2026. Milestone v1.0 was due on 31 August and is still open, with 3 open issues. The repository is not archived. |
| Which repositories depend on a single contributor? | This one: Ananya Gupta wrote all 10 commits. Every other story has at least two authors. Among the 24 public repositories of SRS D-51, only `justmarkham/pandas-videos` has a single author too. |
| What does it use? | From its requirements files: Flask, opencv-python-headless, TensorFlow and pytest |
| Which projects depend on TensorFlow, and which versions? | This one (`==2.12.1` in `requirements.txt`) and ml-pipeline (`~2.17.1` in `pyproject.toml`) |
| Is there already a project that does face recognition? | This one: the first sentence of its README says so |
| How far along is it? | 2 of 3 milestones and 5 of 8 issues closed, 4 of 7 README checklist items done, latest release v0.2.0 |
| Which datasets does it use? | None |
