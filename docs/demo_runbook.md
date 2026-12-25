# Phase 1 demo runbook

How to show the Phase 1 build (SRS 10.1) on one laptop: start the system, ask the API the same question as people in different positions, link repositories and watch them sync live, and show what the workers stored. Everything shown comes from the running system.

Build steps 1 to 5 of SRS 10.3 are done. Retrieval, the agents, the Ask page and the web pages (steps 6 to 8) are not, so the demo uses a terminal and the API's docs page, and shows no answer-quality numbers (SRS 9).

| Part | Shows | SRS |
|---|---|---|
| 1. The running system | Five data services in Docker, the API and three workers as separate processes | 3.1, 3.2, D-28 |
| 2. Who sees what | The same request answered differently for six people | FR-50, FR-52, D-31 |
| 3. Edit rights | Seeing a project is not the same as being allowed to change it | FR-54, D-33, D-35 |
| 4. Linking and live status | Validation, then one person watching their repository sync while another sees nothing | FR-05, FR-06, FR-20, D-45 |
| 5. What the workers stored | Technologies and datasets with the files that show them, contributors, issues | FR-10 to FR-15 |
| 6. Re-sync | A second sync through the same Kafka pipeline | D-41, D-42, D-44 |
| 7. Tests | The test suite, including the scope tests | FR-51 |

## Before the day

1. Rehearse once with this runbook on the dev database.
2. Reset the dev database to the seeded state afterwards, so the ids in this runbook match on the day (the first project created gets id 1). Ids are never reused, so reset even without a rehearsal if projects or repositories were ever added to this database. This deletes everything in the `enterprisemind` database, the demo projects of `data/seed/projects.toml` included, and loads the hierarchy again. Add the demo projects only after the demo, with `scripts.seed_demo_projects` (see the README), because they would take the ids this runbook expects. Stop the API and the workers first; the Kafka commands empty the pipeline's topics, so no event from the rehearsal reaches a worker later.

   ```bash
   cd ~/enterprisemind/backend
   uv run alembic downgrade base
   uv run alembic upgrade head
   uv run python -m scripts.seed_hierarchy ../data/seed/hierarchy.toml
   uv run python -m scripts.set_demo_passwords
   for group in sync-worker analysis-worker index-worker; do
     docker exec enterprisemind-kafka-1 /opt/kafka/bin/kafka-consumer-groups.sh \
       --bootstrap-server localhost:9094 --delete --group "$group"
   done
   for topic in repo.sync.requested repo.snapshot.ready repo.analysis.ready knowledge.updated; do
     docker exec enterprisemind-kafka-1 /opt/kafka/bin/kafka-topics.sh \
       --bootstrap-server localhost:9094 --delete --topic "$topic"
   done
   sleep 10
   uv run python -m scripts.create_kafka_topics
   ```

   Kafka deletes topics in the background; if the last command says a topic is marked for deletion, wait a few seconds and run it again. The clones in `CLONES_PATH` can stay: they are named by GitHub's repository id, and the next sync only fetches what is new, which makes the day's syncs faster.

3. Save the block in [Demo helpers](#demo-helpers) as `~/demo.sh`, for example with `nano ~/demo.sh`.

## Start-up on the day

Do this before the audience watches; it takes about five minutes.

1. Start Docker Desktop and wait until it says the engine is running. From PowerShell:

   ```powershell
   Start-Process "$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe"
   ```

2. In a WSL2 shell, start the data services and make sure the topics exist:

   ```bash
   cd ~/enterprisemind
   docker compose up -d --wait
   cd backend
   uv run python -m scripts.create_kafka_topics
   ```

3. In Windows Terminal, open a WSL2 tab and split it into four panes (Alt+Shift+D). Run one command in each:

   ```bash
   cd ~/enterprisemind/backend && uv run uvicorn app.main:app
   cd ~/enterprisemind/backend && uv run python -m app.workers.sync_worker
   cd ~/enterprisemind/backend && uv run python -m app.workers.analysis_worker
   cd ~/enterprisemind/backend && uv run python -m app.workers.index_worker
   ```

4. Open a second WSL2 tab for the demo with three panes: a wide one on top for commands and two below for the live streams. Run `source ~/demo.sh` in each.
5. In the top pane, `curl -s localhost:8000/api/health` should answer `{"status":"ok"}`.
6. Link the other teams' repositories now, so their facts are ready when the audience watches. Each person adds a project to their own team and links a public repository to it:

   ```bash
   call vikram.singh POST /projects '{"team_id": 2, "name": "Online Checkout", "description": "Card payments for the web shop"}'
   call vikram.singh POST /projects/1/repositories '{"url": "https://github.com/stripe-samples/accept-a-payment"}'
   call karan.malhotra POST /projects '{"team_id": 3, "name": "Pandas Workshop", "description": "Data analysis training material"}'
   call karan.malhotra POST /projects/2/repositories '{"url": "https://github.com/justmarkham/pandas-videos"}'
   call ananya.gupta POST /projects '{"team_id": 4, "name": "Vision Models", "description": "Image classification experiments"}'
   call ananya.gupta POST /projects/3/repositories '{"url": "https://github.com/pytorch/examples"}'
   ```

   Run `overview` until all three show `indexed`; in the dry run that took under a minute.

## Demo helpers

Save this block as `~/demo.sh` and load it with `source ~/demo.sh` in each demo pane. The helpers sign in with `DEMO_USER_PASSWORD` from `.env`, so no password is typed or shown during the demo.

```bash
# Helpers for the Phase 1 demo (docs/demo_runbook.md). Load them with: source ~/demo.sh
cd ~/enterprisemind/backend || return
API=http://localhost:8000/api
DATABASE=${POSTGRES_DB:-enterprisemind}

# Signs in as a demo user and prints the access token: token_for rohan.das
# printf is a shell builtin, so the password shows neither on screen nor in the process list.
token_for() {
  local password
  password=$(grep '^DEMO_USER_PASSWORD=' ../.env | cut -d= -f2-)
  printf '{"email": "%s@technova.test", "password": "%s"}' "$1" "$password" |
    curl -s "$API/auth/login" -H 'Content-Type: application/json' --data @- |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["access_token"])'
}

# Calls the API as a demo user and shows the reply's status and body:
#   call rohan.das GET /me
#   call rohan.das POST /projects '{"team_id": 1, "name": "EnterpriseMind"}'
call() {
  local reply status
  reply=$(mktemp)
  status=$(curl -s -o "$reply" -w '%{http_code}' -X "$2" "$API$3" \
    -H "Authorization: Bearer $(token_for "$1")" -H 'Content-Type: application/json' \
    ${4:+--data "$4"})
  echo "HTTP $status"
  python3 -m json.tool "$reply"
  rm -f "$reply"
}

# Shows the names in a list the API returns to a demo user: names rohan.das /teams
names() {
  curl -s "$API$2" -H "Authorization: Bearer $(token_for "$1")" |
    python3 -c 'import json, sys; print(", ".join(item["name"] for item in json.load(sys.stdin)) or "nothing")'
}

# Sends the same request as six people in different positions: who_sees /projects
who_sees() {
  local person position
  while read -r person position; do
    printf '%-15s %-23s %s\n' "$person" "$position" "$(names "$person" "$1")"
  done <<'PEOPLE'
meera.krishnan Org Manager
arjun.mehta Head of Engineering
kavya.iyer Supervisor of 2 teams
rohan.das Member of Platform
vikram.singh Member of Payments
nisha.kapoor Head of Data Science
PEOPLE
}

# Follows the live sync status as a demo user, one line per event and repository.
watch_sync() {
  curl -sN "$API/events/sync" -H "Authorization: Bearer $(token_for "$1")" |
    python3 -u -c '
import json
import sys
import time

event = ""
for line in sys.stdin:
    now = time.strftime("%H:%M:%S")
    if line.startswith(":"):
        print(now, "ping")
    elif line.startswith("event:"):
        event = line.removeprefix("event:").strip()
    elif line.startswith("data:"):
        data = json.loads(line.removeprefix("data:"))
        repositories = data if isinstance(data, list) else [data]
        if not repositories:
            print(now, event, "- none in scope")
        for repository in repositories:
            commit = (repository["last_synced_sha"] or "")[:7]
            name = repository["owner"] + "/" + repository["name"]
            print(now, event, name, repository["sync_status"], commit)
'
}

# One row per repository: its status and how many facts the workers stored.
overview() {
  docker exec -i enterprisemind-postgres-1 psql -U enterprisemind -d "$DATABASE" <<'SQL'
SELECT r.owner || '/' || r.name AS repository, r.sync_status AS status,
       left(r.last_synced_sha, 7) AS commit,
       (SELECT count(*) FROM repo_files f WHERE f.repository_id = r.id) AS files,
       (SELECT count(DISTINCT t.technology_id) FROM repo_technologies t WHERE t.repository_id = r.id) AS technologies,
       (SELECT count(DISTINCT d.dataset_id) FROM repo_datasets d WHERE d.repository_id = r.id) AS datasets,
       (SELECT count(*) FROM contributors c WHERE c.repository_id = r.id) AS contributors,
       (SELECT count(*) FROM issues i WHERE i.repository_id = r.id AND NOT i.is_pull_request) AS issues,
       (SELECT count(*) FROM issues i WHERE i.repository_id = r.id AND i.is_pull_request) AS pull_requests
FROM repositories r ORDER BY r.id;
SQL
}

# A repository's technologies with how many files show each, frameworks first; languages known
# only from GitHub's language count come last: technologies stripe-samples/accept-a-payment
technologies() {
  docker exec -i enterprisemind-postgres-1 psql -U enterprisemind -d "$DATABASE" -v repository="$1" <<'SQL'
SELECT t.name AS technology, t.category, count(rt.evidence_path) AS files,
       coalesce(min(rt.evidence_path), '(GitHub languages)') AS for_example
FROM repo_technologies rt
JOIN technologies t ON t.id = rt.technology_id
JOIN repositories r ON r.id = rt.repository_id
WHERE r.owner || '/' || r.name = :'repository'
GROUP BY t.name, t.category
ORDER BY count(rt.evidence_path) = 0,
         array_position(ARRAY['framework', 'database', 'language', 'tool', 'library'], t.category::text),
         files DESC, t.name
LIMIT 20;
SQL
}

# A repository's datasets, with the rules that found them and one place each was found:
#   datasets justmarkham/pandas-videos
datasets() {
  docker exec -i enterprisemind-postgres-1 psql -U enterprisemind -d "$DATABASE" -v repository="$1" <<'SQL'
SELECT d.name AS dataset, d.kind, count(*) AS places,
       string_agg(DISTINCT rd.detection_rule, ', ') AS found_by,
       min(rd.evidence_path || coalesce(':' || rd.evidence_line, '')) AS for_example
FROM repo_datasets rd
JOIN datasets d ON d.id = rd.dataset_id
JOIN repositories r ON r.id = rd.repository_id
WHERE r.owner || '/' || r.name = :'repository'
GROUP BY d.name, d.kind
ORDER BY places DESC, d.name LIMIT 15;
SQL
}

# A repository's five most active commit identities: contributors pytorch/examples
contributors() {
  docker exec -i enterprisemind-postgres-1 psql -U enterprisemind -d "$DATABASE" -v repository="$1" <<'SQL'
SELECT c.git_name AS contributor, c.commit_count AS commits, c.first_commit_at::date AS first,
       c.last_commit_at::date AS last,
       (SELECT count(*) FROM contributor_files cf WHERE cf.contributor_id = c.id) AS files_touched
FROM contributors c JOIN repositories r ON r.id = c.repository_id
WHERE r.owner || '/' || r.name = :'repository'
ORDER BY c.commit_count DESC LIMIT 5;
SQL
}

# Every sync job: why it ran, the stage it reached, its commit, and the seconds from the request
# to the end, including any wait behind earlier jobs.
jobs() {
  docker exec -i enterprisemind-postgres-1 psql -U enterprisemind -d "$DATABASE" <<'SQL'
SELECT j.id AS job, r.owner || '/' || r.name AS repository, j.reason, j.status,
       left(j.head_sha, 7) AS commit, j.started_at::time(0) AS requested,
       round(extract(epoch FROM j.finished_at - j.started_at)::numeric, 1) AS seconds, j.error
FROM sync_jobs j JOIN repositories r ON r.id = j.repository_id ORDER BY j.id;
SQL
}

# How far each worker's consumer group has read its topic; LAG 0 means nothing is waiting.
pipeline() {
  docker exec enterprisemind-kafka-1 /opt/kafka/bin/kafka-consumer-groups.sh \
    --bootstrap-server localhost:9094 --describe \
    --group sync-worker --group analysis-worker --group index-worker |
    awk '($1 == "GROUP" && !header++) || $3 ~ /^[0-9]+$/ {print $1, $2, $4, $5, $6}' |
    column -t
}
```

## The demo

About 15 minutes. Commands go in the top pane of the demo tab unless a step says otherwise. The expected results come from the dry run on 2026-12-10.

### 1. The running system

Show the tab with the four panes: the API and the three workers, each its own process. Then:

```bash
docker compose ps --format 'table {{.Service}}\t{{.Image}}\t{{.Status}}'
docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}'
```

Open http://localhost:8000/docs to show the API.

Say: PostgreSQL, Neo4j, Qdrant, Redis and Kafka run in Docker Desktop on WSL2, each with a memory limit from the hardware budget (SRS Appendix B). The API and the workers share no memory; they talk only through Kafka, PostgreSQL and Redis. Neo4j and Qdrant are running but stay empty until step 6.

### 2. Who sees what

```bash
who_sees /teams
who_sees /projects
```

Expected:

```
meera.krishnan  Org Manager             Analytics, Machine Learning, Payments, Platform
arjun.mehta     Head of Engineering     Payments, Platform
kavya.iyer      Supervisor of 2 teams   Payments, Platform
rohan.das       Member of Platform      Platform
vikram.singh    Member of Payments      Payments
nisha.kapoor    Head of Data Science    Analytics, Machine Learning
meera.krishnan  Org Manager             Online Checkout, Pandas Workshop, Vision Models
arjun.mehta     Head of Engineering     Online Checkout
kavya.iyer      Supervisor of 2 teams   Online Checkout
rohan.das       Member of Platform      nothing
vikram.singh    Member of Payments      Online Checkout
nisha.kapoor    Head of Data Science    Pandas Workshop, Vision Models
```

Say: every request computes the person's access scope from the hierarchy, and every query that reads knowledge takes that scope and applies it inside the query (FR-50, FR-51). Kavya supervises two teams and sees both. Nisha heads the other department and sees none of Engineering's projects. Rohan's team has no project yet.

### 3. Edit rights

```bash
call rohan.das GET /projects/1
call rohan.das POST /teams '{"department_id": 1, "name": "Mobile", "supervisor_id": 3}'
call nisha.kapoor POST /teams '{"department_id": 1, "name": "Mobile", "supervisor_id": 3}'
call priya.nair PATCH /projects/1 '{"declared_status": "in_progress"}'
call kavya.iyer PATCH /projects/1 '{"declared_status": "in_progress"}'
```

Expected: 404 "Project not found", 403 "Only the Org Manager and the department head can add or change teams", 404 "Department not found", 403 "Only the project's members and the managers of its team can change it", 200.

Say: a project outside your scope answers 404, the same as one that does not exist, so its existence is not revealed (FR-52). Members cannot add teams (403). Nisha may add teams, but only in her own department; Engineering is outside her scope, so it is not found (404). Priya is in the Payments team and can see Online Checkout, but only the project's members and the team's managers can change it (403, D-35); Kavya, the supervisor, can (200).

### 4. Linking and live status

In the two lower panes, start the live streams:

```bash
watch_sync rohan.das
```

```bash
watch_sync vikram.singh
```

Each starts with a `repositories` line: Rohan has none in scope, Vikram has `stripe-samples/accept-a-payment`. Then, in the top pane, Rohan adds his project and links repositories:

```bash
call rohan.das POST /projects '{"team_id": 1, "name": "EnterpriseMind", "description": "Organizational digital twin built from GitHub"}'
call rohan.das POST /projects/4/repositories '{"url": "https://gitlab.com/technova/portal"}'
call rohan.das POST /projects/4/repositories '{"url": "https://github.com/datasets/covid-19"}'
call rohan.das POST /projects/4/repositories '{"url": "https://github.com/Apurvasharma1001/Enterprise-Mind"}'
```

Expected: 201; 422 "Use the repository's GitHub address", refused before anything is sent to GitHub; 422 "datasets/covid-19 is larger than the 300 MB limit", from GitHub's reply; 201 with `sync_status` `queued`. About five seconds later Rohan's pane shows:

```
21:13:38 repositories - none in scope
21:13:43 repository Apurvasharma1001/Enterprise-Mind queued
21:13:43 repository Apurvasharma1001/Enterprise-Mind syncing
21:13:48 repository Apurvasharma1001/Enterprise-Mind syncing
21:13:48 repository Apurvasharma1001/Enterprise-Mind indexed 433f6ac
```

Vikram's pane shows nothing new, only a `ping` every 15 seconds. Then:

```bash
who_sees /projects
```

EnterpriseMind now shows for Meera, Arjun, Kavya and Rohan, and not for Vikram or Nisha.

Say: linking sends a sync request to Kafka (`repo.sync.requested`). The sync-worker clones the repository and reads GitHub, the analysis-worker reads the clone, and the index-worker records the finished sync. Each worker announces a change on a Redis channel after committing it, and each open stream reads the repository again with its own viewer's scope before sending it (D-45), so a change outside your scope never reaches you. `syncing` shows twice because the sync-worker announces when it starts and again when it has stored GitHub's details; the status stays `syncing` through analysis until the index-worker sets `indexed`.

### 5. What the workers stored

```bash
overview
technologies Apurvasharma1001/Enterprise-Mind
technologies stripe-samples/accept-a-payment
datasets justmarkham/pandas-videos
datasets pytorch/examples
contributors pytorch/examples
```

Say: technologies come from nine kinds of manifest and from GitHub's languages (FR-12); datasets come from data files and from loader calls such as `pd.read_csv` and torchvision's `MNIST` (FR-13). Every row keeps the file, and for datasets the line, that shows it; those references become the citations of answers in step 7. `drinks1.csv` is found twice, as a file in `data/` and where a notebook reads it. Vendored, generated and binary files are skipped (FR-11). Test folders and fixtures are left out as well, and so are loader calls on comment lines and, in documents other than READMEs, everything but links (D-46). Contributors come from git history (FR-15), one row per commit identity; `Soumith Chintala` and `soumith` are most likely one person with two commit email addresses, which is why people list their commit emails on their profile (FR-08).

### 6. Re-sync

```bash
uv run python -m scripts.request_sync Apurvasharma1001/Enterprise-Mind
```

Rohan's pane shows the repository go back to `syncing` and then `indexed`, about four seconds later. `queued` may not show: each announcement makes the stream read the repository's current state, and the sync-worker has usually started by then. Then:

```bash
jobs
pipeline
```

Say: every sync is a job with a stage (D-41); each worker handles a job only at its own stage, so a worker that stops halfway picks the job up again at its next start. `pipeline` shows that each worker's consumer group has read every message of its topic (LAG 0). The Resync button and the GitHub webhook (FR-16, FR-17) come in build step 9 and send the same request.

### 7. Tests

```bash
uv run pytest -q
```

It takes about 20 seconds. Or show the latest run on the repository's GitHub Actions page.

Say: every function that reads knowledge has a test that it returns nothing out of scope, including a supervisor with two teams seeing both and nothing else, and a test that it refuses to run without a scope (FR-51). The tests use their own database, Redis database and Kafka topics, so they can run while the demo is running.

## Measured in the dry run

One run on 2026-12-10 on this laptop, with a new database and no clones. Repositories linked together sync one after another, so their times include waiting behind the ones before them. Sizes are GitHub's. The technologies and datasets columns were counted again after D-46 on the same commits; only EnterpriseMind changed, from 23 technologies and 15 datasets that came from its own tests and examples.

| Repository | Size | Files | Technologies | Datasets | Contributors | Issues and pull requests | Request to `indexed` |
|---|---|---|---|---|---|---|---|
| stripe-samples/accept-a-payment | 33.8 MB | 629 | 110 | 0 | 52 | 1,000 (the cap) | 22.7 s |
| justmarkham/pandas-videos | 1.9 MB | 27 | 1 | 25 | 1 | 11 | 29.2 s |
| pytorch/examples | 41.8 MB | 224 | 27 | 2 | 302 | 1,000 (the cap) | 48.9 s |
| Apurvasharma1001/Enterprise-Mind | 0.6 MB | 190 | 21 | 0 | 1 | 0 | 6.3 s |
| Re-sync of Enterprise-Mind, no new commits | | | | | | | 3.7 s |

- Peak memory of the processes (VmHWM): API 156 MiB, sync-worker 135 MiB, analysis-worker 84 MiB, index-worker 77 MiB; together about 450 MiB, within the 1.0 GB budget for the backend API and workers (SRS Appendix B.3).
- Containers after the syncs (`docker stats`): Kafka 453 MiB of its 800 MiB limit, Neo4j 1.07 GiB of 1.5 GiB, Qdrant 145 MiB of 800 MiB, PostgreSQL 69 MiB of 400 MiB, Redis 9 MiB of 100 MiB.
- `uv run pytest -q`: 434 passed in 20.6 s, with the API and workers running.
- The logs had no errors. The sync-worker logged one warning for each capped repository: "stopped reading .../issues after 10 pages".

## Questions you may be asked

- **Why does EnterpriseMind show no datasets, when its tests are full of dataset names?** Those names are the examples written for its own detectors. Since D-46 the analysers leave out test folders, fixtures and pytest files, loader calls and download commands on comment lines, and everything but links in documents other than READMEs. Before that, EnterpriseMind showed 15 datasets, and Node.js and the uv image among 23 technologies, all from its tests, one comment and one example in the SRS. Its file inventory and contributors still include the tests.
- **Why exactly 1,000 issues and pull requests?** The GitHub client reads at most 10 pages of 100 for each list, the newest first, to stay within the rate limit, and logs a warning when it stops (`MAX_PAGES` in `app/github/client.py`).
- **Why does the same person appear twice in contributors?** A contributor is one commit identity. Someone who committed with two email addresses appears twice until they list both on their profile (FR-08); both rows then link to them. `files_touched` counts only files that still exist in the repository.
- **Why 404 rather than 403 for another team's project?** A 403 would confirm that the project exists. Out-of-scope items are answered exactly like missing ones (FR-52).
- **Is the scope applied after the query?** No. Every function that reads knowledge takes an `AccessScope` and filters inside its SQL, and refuses to run without one (FR-51, `tests/unit/test_scope_required.py`).
- **Where is the question answering?** Build steps 6 to 8: chunks in Qdrant and relationships in Neo4j, retrieval templates that take the scope, the agent workflow with the base Qwen3-4B in Ollama, and the web pages.

## If something goes wrong

| Symptom | What to do |
|---|---|
| `docker compose up -d --wait` says that `ollama-proxy` is unhealthy | Ollama is not running. Start it from the Windows Start menu, or go on without it: nothing in this demo asks the language model. |
| `HTTP 000`, or `token_for` fails with `JSONDecodeError` | The API is not running or not ready. Check its pane; start it again. |
| `token_for` fails with `KeyError: 'access_token'` | Sign-in failed. Run `uv run python -m scripts.set_demo_passwords`. |
| Linking answers 502 | GitHub did not answer. Show the repositories linked before the talk instead. |
| Linking answers 503 | `GITHUB_TOKEN` is missing or its rate limit is used up; the reply says which. |
| A repository stays `queued` | A worker is not running. Start it; it takes the job from Kafka. |
| A repository shows `failed` | `jobs` shows the error. Fix the cause and run `request_sync` again. |
| A stream stops | Streams end after 15 minutes, the access token's lifetime. Run `watch_sync` again. |

## After the demo

Press Ctrl+C in each worker pane and in the API pane, then stop the data services; their data stays in the Docker volumes:

```bash
cd ~/enterprisemind
docker compose stop
```
