# Demo repository stories

Each folder here is the story of one repository in the GitHub organization `technova-demo`: its files, its history, its issues and its releases, written by hand so that the demo questions have known answers (SRS D-19, D-47). The people are the made-up ones in `data/seed/hierarchy.toml`, and TechNova is fictional.

From the backend folder, `scripts.publish_demo_repos` checks a story, builds its history with git and publishes it:

```bash
uv run python -m scripts.publish_demo_repos ../data/demo_repos/payment-service
```

It needs `DEMO_GITHUB_TOKEN` in `.env` (see the main README). It publishes a repository once and refuses one that already exists; to change a published story, delete its repository on GitHub and publish it again.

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
- Labels are GitHub's default ones, Python files compile, TOML files parse, and nothing goes under `.github/workflows/`.

Only commits and tags carry the story's dates. GitHub dates issues, pull requests, milestones and releases when the script creates them.

## Payment Service

A FastAPI service of the Payments team that records card payments for the TechNova web shop. It starts on MongoDB in August 2026. A refund saved while its payment still showed captured (issue 2) and a settlement report that was hard to change (issue 3) lead to the question in issue 4 and to `docs/adr/0001-move-payments-to-postgresql.md`. The move happens on the branch `migrate-to-postgresql`, merged as pull request 7 on 30 October; MongoDB is removed in November and v1.0.0 follows. Work on the two v1.1 issues starts in December.

What EnterpriseMind should find once the repository is published and synced:

| Question | Answer in the story |
| --- | --- |
| Who works on it? | Vikram Singh (9 commits) and Priya Nair (7) of Payments, Rohan Das (2) of Platform, and Kavya Iyer (1, the merge), who supervises both teams |
| What does it use? | From its manifests: FastAPI, SQLAlchemy, Alembic, psycopg and PostgreSQL, uvicorn, pydantic-settings, pytest, httpx, and Python from the Dockerfile; GitHub's language statistics add the languages it detects. MongoDB appears only in the history. |
| Why did it move from MongoDB to PostgreSQL? | Issues 2, 3 and 4, ADR 0001, pull request 7 and the commit messages on its branch |
| How far along is it? | 2 of 3 milestones and 4 of 6 issues closed, 4 of 6 README checklist items done, latest release v1.0.0 |
| What changed recently? | Idempotency keys (2 December, part of issue 5) and retried captures for provider callbacks (4 December, part of issue 6) |
| Which datasets does it use? | None |
