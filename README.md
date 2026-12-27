# EnterpriseMind

EnterpriseMind is an Organizational Digital Twin built from GitHub. People sit in a hierarchy (Org Manager, Department, Supervisor, Team, Member) and link the public GitHub repositories of their projects. Workers ingest those repositories through Kafka into PostgreSQL (facts), Neo4j (relationships) and Qdrant (dense and BM25 search). A LangGraph agent workflow answers questions with cited evidence, limited to what the asker's position in the hierarchy lets them see. The language model is a fine-tuned Qwen3-4B served locally by Ollama.

Requirements and design decisions are in [docs/SRS.md](docs/SRS.md).

## Setup on Windows

The code lives in WSL2 Ubuntu 24.04 at `~/enterprisemind`, not under `/mnt/c`. The data services and the model service run in Docker Desktop, and the model service uses the NVIDIA GPU. The language model runs on the same GPU in Ollama, which is a Windows app.

1. In PowerShell, install Ubuntu 24.04 and make it the default WSL distro:

   ```powershell
   wsl --install -d Ubuntu-24.04
   wsl --set-default Ubuntu-24.04
   ```

2. In Docker Desktop, open Settings, Resources, WSL integration and turn on Ubuntu-24.04.
3. In Ubuntu, install uv:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

4. In Ubuntu, install Node.js 24 for the web pages. It goes into your home folder, so it needs no password. Open a new Ubuntu window afterwards.

   ```bash
   mkdir -p ~/.local/lib ~/.local/bin
   curl -LsSf https://nodejs.org/dist/v24.24.0/node-v24.24.0-linux-x64.tar.xz | tar -xJ -C ~/.local/lib
   ln -s ~/.local/lib/node-v24.24.0-linux-x64/bin/{node,npm,npx} ~/.local/bin/
   ```

5. In PowerShell, install Ollama. Then open a new PowerShell window and download the language model (2.5 GB). From then on, Ollama starts with Windows.

   ```powershell
   winget install --id Ollama.Ollama
   ollama pull qwen3:4b-instruct-2507-q4_K_M
   ```

## Run

All commands run in a WSL2 shell from `~/enterprisemind`.

Start the data services and the model service after setting the passwords and `JWT_SECRET_KEY` in `.env` (the comment above `JWT_SECRET_KEY` shows how to generate one):

```bash
cp .env.example .env
docker compose up -d
docker compose ps
```

The first start builds the image of the model service and downloads about 5 GB for it: PyTorch with its CUDA libraries and the two bge models. The image takes 13 GB of disk space, and later starts need no internet (SRS D-53). All seven services should show `healthy`; `ollama-proxy` does so only while Ollama is running. Neo4j Browser is at http://localhost:7474 and the Qdrant dashboard at http://localhost:6333/dashboard.

PostgreSQL and Neo4j store their passwords when their volumes are first created. Changing `.env` later does not change them; either change the password inside the database or remove the volumes with `docker compose down -v`, which deletes all stored data.

Create the tables and load the demo organization (12 people in 2 departments and 4 teams, from `data/seed/hierarchy.toml`):

```bash
cd backend
uv run alembic upgrade head
uv run python -m scripts.seed_hierarchy ../data/seed/hierarchy.toml
```

The seed loads only into an empty database. To start again, run `uv run alembic downgrade base`, which deletes the tables and their data, and then both commands again.

Create the Kafka topics of the ingestion pipeline. The broker does not create topics by itself (SRS D-40), and the script creates only the topics that are missing, so it is safe to run again:

```bash
uv run python -m scripts.create_kafka_topics
```

Give the demo users a password. Every user without one gets `DEMO_USER_PASSWORD` from `.env`; users who already have a password keep it:

```bash
uv run python -m scripts.set_demo_passwords
```

Reading repositories from GitHub needs a token. On GitHub, open Settings, Developer settings, Personal access tokens, Fine-grained tokens, and generate a token with an expiry date whose repository access is "Public repositories" (read-only). Put it in `.env` as `GITHUB_TOKEN`. The API starts without it; only requests that ask GitHub, such as linking a repository, need it (SRS D-34).

Run the backend and its checks:

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload
docker compose --profile tests up -d --wait neo4j-test    # the tests' own small Neo4j
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

The API answers at http://localhost:8000/api/health. It does not start without Kafka, because linking a repository sends a sync request (SRS D-42).

The web pages run in another WSL2 shell, next to the API:

```bash
cd frontend
npm ci
npm run build
npm start
```

Open http://localhost:3000 and sign in with a demo email, such as `kavya.iyer@technova.test`, and the demo password. The first page lists the projects that this person may see: a supervisor those of the teams that they supervise, a member those of their own team, and the Org Manager all of them. A click on a project opens its page: how complete it is, as an estimate with its signals, what is still to do, and its repositories, people, technologies, datasets and files, with links to what shows them on GitHub (SRS D-66). The page Organization shows the departments, teams and people. The other pages are being built (SRS D-65). You stay signed in until you press Sign out, or until seven days have passed without a visit. The pages ask the API at http://localhost:8000; for another address, put it before the command, as in `API_URL=http://localhost:8011 npm start`.

To change the pages, run `npm run dev` instead of the last two commands. It shows every change at once, but takes about 1 GB of memory; the built pages take 0.1 to 0.4 GB. These are the checks:

```bash
npm run lint     # npm run format repairs the layout
npm test
npm run build    # also checks the types
```

To try signing in, open http://localhost:8000/docs and run `POST /api/auth/login` with a demo email, such as `rohan.das@technova.test`, and the demo password. Press Authorize, paste the `access_token` from the reply, and run `GET /api/me`. The access token lasts 15 minutes; `POST /api/auth/refresh` swaps the refresh token for a new pair.

The same page edits the hierarchy with `POST` and `PATCH` on `/api/departments`, `/api/teams` and `/api/users`. Each person can change only what their role manages: the Org Manager (`meera.krishnan@technova.test`) everything, a department head their department's teams, supervisors and members, and a supervisor the members of their teams (SRS D-33). Someone added this way has no password until `uv run python -m scripts.set_demo_passwords` runs again.

Each person sets their own GitHub username and commit emails with `PATCH /api/me`, for example `{"commit_emails": ["rohan.das@technova.test", "rohan@personal.test"]}`. The list replaces the stored one, and only that person sees it, in `GET /api/me` (SRS D-38). Each demo user starts with their work address. A change links the person to their commits in every repository already analysed, straight away (SRS D-43).

Projects work the same way. `POST /api/projects` adds a project to a team in your scope, and `POST /api/projects/{id}/repositories` with `{"url": "https://github.com/octocat/Hello-World"}` links a public repository after one request to GitHub. A member changes only the projects they belong to; the team's supervisor, the department head and the Org Manager change every project of the team (SRS D-35). Linking also requests the repository's first sync, and the repository shows the sync status `queued` until the sync-worker starts it.

Run the sync-worker in a second WSL2 shell. It reads GitHub with `GITHUB_TOKEN` and keeps a clone of each repository in the folder `CLONES_PATH` names in `.env`:

```bash
cd backend
uv run python -m app.workers.sync_worker
```

For each sync it clones or fetches the repository, stores its languages, issues and pull requests, releases and milestones, and hands the job on to the analysis-worker at the stage `analyzing` (SRS D-42). Ctrl+C stops it; a sync it was in the middle of runs again at the next start. To request a sync of one linked repository, or of all of them, by hand:

```bash
uv run python -m scripts.request_sync octocat/Hello-World
uv run python -m scripts.request_sync --all
```

Run the analysis-worker in a third WSL2 shell. It reads the same `CLONES_PATH` and sends no GitHub API requests:

```bash
cd backend
uv run python -m app.workers.analysis_worker
```

For each synced job it checks out the job's own commit in the clone, stores the repository's files, technologies, datasets, contributors and the checklist of its README, links contributors to people by their commit emails and GitHub usernames, and hands the job on to the index-worker at the stage `indexing` (SRS D-43). Tests and their fixtures count as files but not as technologies or datasets, and a loader call written in a comment, or in a document other than a README, does not count as using a dataset (SRS D-46). Files that a repository's `.gitattributes` marks `linguist-vendored` or `linguist-generated`, such as this project's demo repository stories, are left out altogether (SRS D-48). Ctrl+C stops it; an analysis it was in the middle of runs again at the next start.

Run the index-worker in a fourth WSL2 shell. It needs the model service, so first wait until `docker compose ps` shows that as `healthy`:

```bash
cd backend
uv run python -m app.workers.index_worker
```

For each analysed job it cuts the files of the job's commit into chunks and compares them with the chunks in the Qdrant collection `chunks`. It gets vectors from the model service for the new ones only, stores them, and deletes the chunks that the files no longer give (SRS D-54, D-55). Its log says how many chunks each job added and deleted; a sync without new commits adds none. To look at the stored chunks, open the collection `chunks` at http://localhost:6333/dashboard. Then it copies what the sync found into the knowledge graph (SRS D-58), records the job's commit and the time as the repository's last sync, shows the repository as `indexed` and sends `knowledge.updated` (SRS D-44). `GET /api/projects/{id}/repositories` shows these as `last_synced_sha`, `last_synced_at` and `sync_status`. With all three workers running, a linked repository goes from `queued` through `syncing` to `indexed`, or to `failed` if its sync fails. While a newer sync of the same repository waits or runs, an older job leaves the status to it. If Qdrant, the model service or Neo4j does not answer, a job fails after three attempts, and the next sync of the repository goes on where that one stopped.

Pages follow the sync status live through `GET /api/events/sync`, a stream of server-sent events (SRS D-45). It starts with a `repositories` event that lists every repository in your scope, then sends a `repository` event each time one of them changes, and ends after 15 minutes, when the client opens it again with a fresh access token. To watch it, copy an `access_token` from `POST /api/auth/login` on the docs page, run `read -rs TOKEN` in a WSL2 shell, paste the token and press Enter, then:

```bash
curl -N -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/events/sync
```

Link or sync a repository in another shell and its `queued`, `syncing` and `indexed` arrive as they happen. While nothing changes, the stream sends a `: ping` line every 15 seconds.

The demo repositories live in the GitHub organization `technova-demo` (SRS D-39). Only the demo scripts write there, with `DEMO_GITHUB_TOKEN` in `.env`: a fine-grained token whose resource owner is `technova-demo`, with access to all its repositories and "Read and write" on the repository permissions Administration, Contents, Issues and Pull requests. [This link](https://github.com/settings/personal-access-tokens/new?name=technova-demo+publishing&description=EnterpriseMind+demo+scripts+only&target_name=technova-demo&expires_in=30&administration=write&contents=write&issues=write&pull_requests=write) opens GitHub's new-token form with these settings filled in, except Repository access, where you choose "All repositories". `uv run python -m scripts.check_demo_token` checks that GitHub accepts the token, that the organization exists and that the token may create repositories, without creating anything or printing the token.

The six demo repositories are written as stories in `data/demo_repos`, one folder each, and published once (SRS D-47, D-49). From the backend folder, `uv run python -m scripts.publish_demo_repos ../data/demo_repos/payment-service` checks the story against its rules and the seed hierarchy, builds its history with git and publishes it to `technova-demo` with its issues, milestones, pull request and releases; it lists every broken rule before it sends anything. It refuses a repository that already exists, so to publish a story again, delete its repository on GitHub first. Several story folders can be given at once. `data/demo_repos/README.md` describes the story format and what EnterpriseMind should answer about each story.

`data/seed/projects.toml` lists the demo projects: 19 projects of the four teams with their members, declared status and repositories, which are the six demo repositories and 24 public ones (SRS D-51). With the hierarchy loaded, the Kafka topics created and `GITHUB_TOKEN` in `.env`, this command from the backend folder adds the projects, links the repositories and requests a sync of each:

```bash
uv run python -m scripts.seed_demo_projects ../data/seed/projects.toml
```

The three workers then sync them one after another. On the development laptop, the first sync of 31 repositories took just under five minutes, and a later one that also filled the search index just under four. The script adds each project in the name of its first member, with the rights that person has in the API. It leaves projects that exist as they are and adds only the members and repositories they lack, so it can run again, for example after GitHub's rate limit stopped it.

Once the repositories are indexed, you can search them in the name of a demo person:

```bash
uv run python -m scripts.search_as_user rohan.das@technova.test "How does somebody log in?"
uv run python -m scripts.search_as_user karan.malhotra@technova.test "How does somebody log in?"
```

PostgreSQL first lists the repositories that the person may see, and Qdrant searches only those, by meaning and by words. The reranker then has a second vote on the order of the 30 best chunks (SRS D-56). Each line names a repository, a file, its lines and the functions or headings in them. Both people ask the same question, but Rohan gets files of the Platform team's repositories and Karan only files of the Analytics team's.

The facts of a project need no search. Fixed queries read them from PostgreSQL (SRS D-57), and this prints them as a demo person sees them:

```bash
uv run python -m scripts.show_project_facts vikram.singh@technova.test "payment service"
uv run python -m scripts.show_project_facts ananya.gupta@technova.test ml-pipeline --language Python
uv run python -m scripts.show_project_facts karan.malhotra@technova.test "payment service"
```

It names the project's status, how complete it is, its people, technologies, datasets and files, with links to the files on GitHub that show them. Completion is an estimate: the range from the lowest to the highest of the signals listed below it. `--language` and `--folder` list the matching files instead of counting all of them. The last command finds nothing, because the Payment Service belongs to another team than Karan's; a project that does not exist gets the same reply.

The knowledge graph in Neo4j shows how people, teams, projects, repositories, files, technologies and datasets are connected (SRS D-58). It is a copy of what PostgreSQL holds. The index-worker updates it after each sync, and the API right after each edit of a department, team, person, project or link. This fills it for the first time, or builds it again, in a few seconds and without asking GitHub:

```bash
uv run python -m scripts.rebuild_graph
```

It prints how many nodes and relationships of each kind the graph then holds. Two fixed queries read what surrounds a project, and which technologies and datasets other projects use too:

```bash
uv run python -m scripts.show_project_graph nisha.kapoor@technova.test "crop prediction"
uv run python -m scripts.show_project_graph karan.malhotra@technova.test "crop prediction"
```

Nisha Kapoor heads the Data Science department, so the first shared item is the Kaggle dataset that ML Pipeline of the Machine Learning team uses too. Karan Malhotra belongs to the Analytics team and sees only what that team's own projects share. To see the graph drawn, open Neo4j Browser at http://localhost:7474, sign in as `neo4j` with `NEO4J_PASSWORD` from `.env`, and run this query. Neo4j Browser knows no access scope, so it is only for the developer:

```cypher
MATCH path = (:Project {name: "Crop Prediction"})-[:HAS_REPOSITORY]->()-[:USES_DATASET]->()
    <-[:USES_DATASET]-()<-[:HAS_REPOSITORY]-(:Project)
RETURN path
```

`evaluation/benchmark` holds two files of questions for the search, each question with the files and lines that answer it: 30 written for this purpose, and 106 that each ask what one function or class does. This measures how early the search finds an answer:

```bash
uv run python -m scripts.measure_search meera.krishnan@technova.test ../evaluation/benchmark/search_questions.jsonl
uv run python -m scripts.measure_search meera.krishnan@technova.test ../evaluation/benchmark/search_function_questions.jsonl
```

It prints the share of questions with a right chunk among the first 1, 3, 5 and 10, and the mean of 1 / place (MRR), before and after the reranker's vote. Questions about repositories that the person may not see are left out. The public repositories go on changing, so after a new sync the numbers can differ a little.

The model service turns text into vectors and scores how well a passage answers a query (SRS D-53). To try it, open http://localhost:8001/docs and run `POST /rerank` with a `query` and a few `passages`: the reply has one score from 0 to 1 per passage, in the order of the passages. `POST /embed` takes up to 64 texts and their `kind`, `query` or `passage`, and returns 768 numbers for each. Both models run on the GPU. To move them to the processor, set `MODEL_DEVICE=cpu` in `.env` and run `docker compose up -d` again.

Its tests run without PyTorch, with a stand-in for the models. The checks of the real models, marked `live`, ask the running container:

```bash
cd model_service
uv run pytest
uv run pytest -m live
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

The language model runs in Ollama on Windows, and Ollama answers only there. Code in WSL2 reaches it through the container `ollama-proxy`, at the address `OLLAMA_BASE_URL` in `.env`; `OLLAMA_MODEL` names the model (SRS D-59). This sends the model one sentence and prints the reply as it is written:

```bash
cd backend
uv run python -m scripts.ask_model "Say hello in five words."
```

The model sees only this sentence, so it knows nothing about the projects. If the script says that the connection failed, Ollama or the container is not running: start Ollama from the Windows Start menu, and the container with `docker compose up -d`. `uv run pytest -m live` runs the nine tests that ask the real model; `uv run pytest` leaves them out.

The Planner Agent uses the model to turn a question into a plan (SRS D-60). The model says which of nine topics the question is about and which project it names, and code finds that project among those the person may see. This prints the plan:

```bash
uv run python -m scripts.show_plan rohan.das@technova.test "Who works on the auth servce?"
uv run python -m scripts.show_plan rohan.das@technova.test "Who works on the payment service?"
```

The first plan has the Auth Service in spite of the typing mistake. The second one finds no project, because the Payment Service belongs to another team than Rohan's; a project that does not exist gives the same line. The instructions for the model are in `app/llm/prompts/planner.txt`. `evaluation/benchmark` holds 60 questions with their right plans, and 105 more in `planner_tuning_questions.jsonl` that were used to improve the instructions. This counts how many of the 60 get a right plan:

```bash
uv run python -m scripts.measure_planner meera.krishnan@technova.test ../evaluation/benchmark/planner_questions.jsonl
```

It prints the share of right plans, the time that a plan takes, and the first mistake of each wrong one.

Three agents then collect the evidence for an answer (SRS D-61). One reads facts from PostgreSQL, one searches the code and the documents, and one asks the knowledge graph what projects share. This prints the plan of a question and its evidence:

```bash
uv run python -m scripts.show_evidence rohan.das@technova.test "How does login work in the auth service?"
uv run python -m scripts.show_evidence nisha.kapoor@technova.test "Is any other team using the same dataset as Crop Prediction?"
```

Each piece of evidence has a number, which the answer cites, and a link to what shows it: a page on GitHub, or the project's page in the web interface, such as `/projects/5`. Facts are full sentences. Of a piece of a file, only the place is printed. The second question finds a dataset that the ML Pipeline uses too. Asked by karan.malhotra@technova.test, it finds none, because the ML Pipeline belongs to another team than Karan's.

The Reasoning Agent lets the model write the answer from this evidence, in one to three short statements that each name their sources, and the Verification Agent checks every number and name in them (SRS D-62). LangGraph runs all agents in order. This asks a question as a demo person and prints each statement as soon as it is checked, then its sources:

```bash
uv run python -m scripts.ask_as_user rohan.das@technova.test "How does login work in the auth service?"
uv run python -m scripts.ask_as_user nisha.kapoor@technova.test "Is any other team using the same dataset as Crop Prediction?"
uv run python -m scripts.ask_as_user rohan.das@technova.test "How complete is the payment service?"
```

The first statement comes after one to four seconds, a long answer is complete after about six, and starting the script takes two. After a pause of half an hour, the first answer takes about five seconds longer, because Ollama has to load the model again. The third question gets "I can't find that within your access scope", because Rohan may not see the Payment Service; vikram.singh@technova.test gets an answer. The instructions for the model are in `app/llm/prompts/reasoning.txt`.

A question can also go on from the ones before it. The Memory Agent then lets the model write it in full first, and the other agents work with that (SRS D-64). Several questions make one conversation:

```bash
uv run python -m scripts.ask_as_user rohan.das@technova.test "Who works on the auth service?" "How complete is it?" "What about the inventory api?"
```

Before each further answer, the script prints how the question was understood, such as "In full: How complete is the auth service?". This takes about 0.3 seconds. The instructions are in `app/llm/prompts/memory.txt`. `evaluation/benchmark` holds 60 follow-up questions, each with the conversation before it and its right plan, and 62 more in `follow_up_tuning_questions.jsonl` that were used to improve the instructions. This counts how many of the 60 get a right plan:

```bash
uv run python -m scripts.measure_planner meera.krishnan@technova.test ../evaluation/benchmark/follow_up_questions.jsonl
```

The API gives the same answers and stores them (SRS D-63). On the docs page, sign in as above and run `POST /api/ask` with a question. The page shows the reply once it is complete: the ids of the chat and the question, each statement, and the sources. To go on in the same chat, send its `chat_session_id` with the next question, which can then be as short as "How complete is it?". `GET /api/ask/{message_id}/trace` shows what each step of an answer did and how long it took, but only to the person who asked. With `POST /api/ask/{message_id}/feedback`, the same person can rate the answer as `helpful` or `not_helpful` and add a comment; a new rating takes the place of the last one (SRS D-64). To see the statements arrive one by one, put an access token into `TOKEN` as for the sync status, then:

```bash
curl -N -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"question": "How does login work in the auth service?"}' http://localhost:8000/api/ask
```

Closing the connection stops the model. The table `audit_log` keeps every question with the teams that the person could see and the links of all evidence that the model got, also when there was no answer.

The backend's integration tests need PostgreSQL, Redis, Kafka and Qdrant running, and also `neo4j-test`, a small Neo4j of their own. Neo4j Community has a single database and the tests start with an empty graph, so in the main Neo4j they would delete the knowledge graph. `neo4j-test` keeps its data in memory, uses up to 0.8 GB, and stops with `docker compose --profile tests stop neo4j-test`. The tests rebuild their own database, `enterprisemind_test`, on every run and never touch the main one. In Redis they use database 15 and empty it, so a running server's refresh tokens in database 0 are kept. In Qdrant they use a collection of their own, `chunks_test`, with made-up vectors and scores, so they need neither the model service nor the GPU. Pub/sub channels are shared by every Redis database, so the tests announce sync status changes on channels with random names. The cloner, git history, file inventory, repository analysis, sync-worker, analysis-worker and index-worker tests run git against repositories they create in a temporary folder, and the tests that need GitHub get prepared replies instead; no test calls GitHub.
