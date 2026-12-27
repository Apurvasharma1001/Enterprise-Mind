# CLAUDE.md

Instructions for Claude Code when working in the EnterpriseMind repository. Read this before writing any code. The full requirements are in `docs/SRS.md`; the decisions behind them are in its Section 11. If a request conflicts with a decision there, say so before coding.

## Project in one paragraph

EnterpriseMind is an Organizational Digital Twin built from GitHub. Users sit in a hierarchy (Org Manager → Department → Supervisor → Team → Member). Members link public GitHub repositories to their projects. Workers ingest those repositories through Kafka into PostgreSQL (facts), Neo4j (relationships) and Qdrant (dense + BM25 chunks). A LangGraph agent workflow answers questions with cited evidence, filtered by the user's access scope before retrieval. The language model is a fine-tuned Qwen3-4B served locally by Ollama. This is a B.Tech final-year project written by one developer, Apurva, who must be able to explain every line during evaluation.

## Hard rules

1. **No hosted LLM APIs.** Never add `openai`, `anthropic`, `google-generativeai`, `cohere`, `mistralai` or similar SDKs, and never call a hosted model endpoint. All models run locally: Ollama for the LLM, the `model_service` for embeddings and reranking.
2. **Permission scope is mandatory.** Every function that reads knowledge (SQL repository, Cypher template, Qdrant search) takes an `AccessScope` argument and applies it inside the query. A function that reads knowledge without a scope is a bug. Never filter results after retrieval as the only protection.
3. **The LLM never writes SQL or Cypher.** Retrieval tools are parameterized templates. The Planner chooses a template and fills parameters; code validates them.
4. **GitHub access only through the REST API and git.** No HTML scraping. Respect `x-ratelimit-remaining`. Public repositories only. The app only reads GitHub; only the demo scripts write, to the demo organization, with `DEMO_GITHUB_TOKEN` (SRS D-39).
5. **Fit the hardware.** 8 GB VRAM, 16 GB RAM. Do not add services or models without checking the budget in SRS Appendix B. Do not raise the Ollama context above 8,192 without asking.
6. **No fabricated numbers.** Never hard-code metrics, fake progress percentages or sample evaluation results. Completion is always shown as an estimate with its signals.
7. **Windows host.** The machine runs Windows. Code must work in Docker Desktop (WSL2 backend) and inside WSL2 Ubuntu. Do not assume native Linux services, a Linux GPU driver, or that Kafka or vLLM can run on Windows directly.
8. **Terminology.** Use "Knowledge Maintenance Agent", "knowledge concentration risk", "contributors with strong evidence of relevant technical experience", "permission-aware retrieval". Never use "surveillance", "employee digital twin", "Learning Agent", "the expert" or "employee knowledge risk" in code, UI text or docs.

## Development environment (Windows)

- The repository lives in the WSL2 file system at `~/enterprisemind`, never under `/mnt/c`. Run all commands from a WSL2 shell unless a step says PowerShell.
- Data services (PostgreSQL, Neo4j, Qdrant, Redis, Kafka) and the model service run in Docker Desktop. Use named volumes, not bind mounts to Windows paths.
- Ollama runs as the native Windows app. From containers use `http://host.docker.internal:11434`; from WSL2 use the URL in `OLLAMA_BASE_URL` (set in `.env`), where the container `ollama-proxy` passes connections on (D-59). Never hard-code `localhost` for Ollama.
- Kafka has two listeners: `kafka:9092` for containers and `localhost:9094` for code running in WSL2. Read the bootstrap address from config.
- The model service container requests the GPU with `deploy.resources.reservations.devices` (driver `nvidia`). PyTorch must be a CUDA 12.8+ build for the Blackwell GPU.
- Fine-tuning code in `training/` runs in a WSL2 virtual environment with Docker Desktop and Ollama stopped. Never start training from a script that also starts services.
- WSL2 is capped at 8 GB in `.wslconfig`; every service in `docker-compose.yml` has a `mem_limit`. Keep new services within the budget in SRS Appendix B.
- Use `pathlib` for paths and keep Unix line endings (`.gitattributes`: `* text=auto eol=lf`). Shell scripts are bash and run inside WSL2.

## Repository layout

```
enterprisemind/
  README.md
  CLAUDE.md
  .gitattributes
  docker-compose.yml
  .env.example
  .github/
    workflows/                  CI: lint, type check and tests
  docs/
    SRS.md
    demo_runbook.md             how to run the Phase 1 demo
    diagrams/
  backend/
    pyproject.toml
    alembic/                    database migrations
    app/
      main.py                   FastAPI app factory and router registration
      config.py                 settings from environment (pydantic-settings)
      api/                      HTTP routes, one file per resource
        auth.py  users.py  hierarchy.py  projects.py  repositories.py
        ask.py  graph.py  webhooks.py  sync_events.py  health.py
        project_facts.py        everything that a project's page shows, in one reply (D-66)
        dependencies.py         per-request database session, Redis, settings and GitHub client
        field_types.py          Pydantic types for ids, names, emails, GitHub usernames and more
        error_replies.py        JSON replies for refused edits and failed GitHub requests
      auth/
        passwords.py            Argon2id hashing
        login.py                email and password check
        tokens.py               JWT create/verify
        refresh_tokens.py       refresh tokens stored in Redis; a used one runs out after 30 seconds (D-65)
        access_scope.py         AccessScope and the Access Guard
        edit_rights.py          which roles may change which positions and projects (FR-54)
        dependencies.py         FastAPI dependencies (current_user, scope)
      db/
        session.py
        models/                 SQLAlchemy models, one file per aggregate
        repositories/           query functions, all scope-aware
          hierarchy.py          scoped reads of departments, teams and people
          hierarchy_edits.py    department and team edits, and the shared lookups
          user_edits.py         adding and changing people
          profile_edits.py      a user's own GitHub username and commit emails (FR-08)
          projects.py           scoped reads of projects, their members and repositories
          project_edits.py      adding and changing projects and their members
          repository_links.py   linking GitHub repositories to projects and unlinking them
          sync_jobs.py          sync jobs and their stages (no scope: a job holds no knowledge)
          chats.py              a person's own questions, answers and ratings, and the audit log (D-63, D-64)
      github/
        client.py               REST client with rate-limit handling
        cloner.py               blobless clone, fetch, diff
        git_history.py          each commit's author, time and changed paths
        rate_limit.py           rate limit headers, the reserve, when to retry
        repository_facts.py     records read from the REST replies
        repository_url.py       owner and name from a pasted address
        webhook_signature.py
      analysis/                 Repository Analysis Agent
        file_inventory.py       files to analyze, with language, size and last commit; test paths
        languages.py            a file's language from its name
        manifests/              one parser per manifest type; reader.py finds them
        known_technologies.py   well-known frameworks, tools and databases
        technologies.py         technologies from dependencies and GitHub's languages
        dataset_detector.py     data files, LFS pointers, DVC files and datasets named in text
        dataset_rules.py        patterns for datasets named in code, notebooks and READMEs
        contributors.py         each author's commits and changed files, without bots
        repository_analysis.py  the analyzers in order over one checked-out commit
        completion_signals.py   checklist items of the README (D-57)
        outline.py              functions, classes, headings and notebook cells of a file
        chunker.py              files cut into chunks for the search index
      knowledge/                Knowledge Maintenance Agent
        postgres_writer.py
        contributor_links.py    contributors linked to users by commit email, then GitHub login
        graph_mapping.py        which rows of PostgreSQL become which nodes and relationships (D-58)
        graph_writer.py         copies them into Neo4j after each sync and each edit
        vector_writer.py        chunks and their vectors in Qdrant; embeds only the new ones
      retrieval/
        vector_search.py        Qdrant hybrid query (dense + BM25, RRF), then the reranker's second vote
        sql_templates.py        the queries for a project's facts, with one scope check for all
        project_names.py        the projects that a name means, also misspelled or in part (D-60, D-62)
        project_facts.py        a project's state, people, technologies, datasets and files
        project_estimates.py    from the state: active or not, and the range of completion
        evidence.py             where a fact can be checked: on GitHub, or on the project's page
        cypher_templates.py     the queries around a project, only through what the user may see
        project_graph.py        what surrounds a project, and what it shares with other projects
        model_service_client.py  vectors for texts, and the reranker's scores for passages
        evidence_pack.py        the evidence for a question, shortened and numbered E1 to En (D-61)
      agents/
        state.py                what the steps of the workflow hand on, and one statement of an answer
        planner.py              a question's topics, its project and what to look for (D-60)
        structured_data.py      the facts that a plan asks for, from PostgreSQL (D-61)
        status_sentences.py     status and completion in full sentences, each with its link
        list_sentences.py       people, technologies, datasets and files in full sentences
        wording.py              "1 commit" or "3 commits", "a, b and c"
        research.py             pieces of code and documents that fit what a plan looks for
        knowledge_graph.py      what a project shares with others in scope, from Neo4j
        memory.py               a follow-up question in full, written by the model from what was asked before (D-64)
        reasoning.py            the answer as short statements, written by the model from the evidence (D-62)
        verification.py         checks the numbers and names of a statement against its sources
        fixed_replies.py        what is said when nothing can be looked up or nothing answers
        workflow.py             connects the agents with LangGraph, and switches LangSmith off
        answer.py               an answer while it is written: its statements, sources and steps (D-63)
      llm/
        ollama_client.py
        prompts/                prompt templates as .txt or .jinja files
      events/
        topics.py               topic names and event schemas
        producer.py
        sync_requests.py        save a sync job, then send its request
        sync_status.py          announce sync status changes on Redis
      workers/
        consumer.py             the loop every worker runs: retries, dead-letter topics
        sync_worker.py          clone or fetch, GitHub's lists, the snapshot event
        analysis_worker.py      check out the job's commit, run the analyzers, store the facts
        index_worker.py         update the search index and the graph, record the synced commit, knowledge.updated
    tests/
      unit/
      integration/
      fake_model_service.py     made-up vectors and scores instead of the model service
      fake_ollama.py            prepared replies instead of the language model
      github_replies.py         GitHub REST replies and a fake GitHub for the tests
      recording_channel.py      a sync status channel that also keeps what it announces
      recording_producer.py     a Kafka producer that keeps events instead of sending them
    scripts/                    run from backend/ with: uv run python -m scripts.<name>
      seed_hierarchy.py
      set_demo_passwords.py
      create_kafka_topics.py
      request_sync.py
      check_demo_token.py
      publish_demo_repos.py
      seed_demo_projects.py
      search_as_user.py
      show_project_facts.py
      rebuild_graph.py
      show_project_graph.py
      measure_search.py
      ask_model.py
      show_plan.py
      measure_planner.py
      show_evidence.py
      ask_as_user.py
  data/
    seed/
      hierarchy.toml            demo organization for seed_hierarchy
      projects.toml             demo projects and the 30 repositories they link, for seed_demo_projects (D-51)
    demo_repos/                 demo repository stories for publish_demo_repos (D-47); marked vendored, so the analysis skips them (D-48)
  model_service/                embeddings + reranker (FastAPI, PyTorch)
  frontend/                     Next.js App Router, TypeScript
    proxy.ts                    runs before each page: renews the sign-in, or asks for one (D-65)
    app/
      sign-in/                  the sign-in page, and what signing in and out does
      (signed-in)/              the pages with the menu, one folder each
    components/
    lib/
      session.ts                the two cookies that keep a sign-in
      organization.ts           the lists of departments, teams and people as one hierarchy
      projects.ts               the words for a project's status and signals, and what shows them
      found-items.ts            technologies and datasets by kind, each with the files that show it
      file-tree.ts              the files of a project in their folders
      dates.ts                  days, and how long ago they were
      api/                      typed API client
  training/
    data_generation/            T1-T4 generators and filters
    configs/
    train_qlora.py
    export_gguf.py
    Modelfile
  evaluation/
    benchmark/                  questions.jsonl with gold answers; search_*.jsonl with the files and lines that answer each question (D-56); planner_*.jsonl with the right plans for each question (D-60); follow_up_*.jsonl the same for questions that go on from earlier ones (D-64)
    run_benchmark.py
    run_leakage_tests.py
    run_ablation.py
```

Put new code where it belongs in this layout. Ask before adding a new top-level folder.

## Tech stack and versions

- Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async, asyncpg driver), Alembic, LangGraph, aiokafka, neo4j driver, qdrant-client, redis-py, httpx, argon2-cffi (password hashing), PyJWT (access tokens), tree-sitter with its Python, JavaScript, TypeScript and Java grammars (functions and classes in code).
- PostgreSQL 16, Neo4j 5 Community, Qdrant, Redis 7, Apache Kafka in KRaft mode (single broker).
- Ollama as the native Windows app, model `enterprisemind:4b` (base `qwen3:4b-instruct-2507-q4_K_M` until the fine-tune is ready).
- Model service: sentence-transformers / FlagEmbedding with `BAAI/bge-base-en-v1.5` and `BAAI/bge-reranker-base`.
- Frontend: Next.js (App Router) on Node.js 24, TypeScript strict, Tailwind CSS, Cytoscape.js for the graph.
- Training: Unsloth, TRL, PEFT, bitsandbytes; CUDA 12.8+ (Blackwell).
- Tooling: `uv` for Python dependencies, `ruff` for lint and format, `mypy` (strict on `app/auth`, `app/retrieval`), `pytest`; `eslint`, `prettier` and Node.js's own test runner for the frontend.

Ask before adding any dependency not listed here. Prefer the standard library.

## Commands

All commands run in a WSL2 shell inside `~/enterprisemind`, except the Ollama ones, which run in PowerShell.

```
docker compose up -d                         start data services and model service
cd backend && uv run uvicorn app.main:app --reload
cd backend && uv run alembic upgrade head
cd backend && uv run python -m scripts.create_kafka_topics    create the missing Kafka topics
cd backend && uv run python -m app.workers.sync_worker        run the sync-worker
cd backend && uv run python -m app.workers.analysis_worker    run the analysis-worker
cd backend && uv run python -m app.workers.index_worker       run the index-worker; needs the model service
cd backend && uv run python -m scripts.request_sync --all     request a sync of every linked repository
docker compose --profile tests up -d --wait neo4j-test        start the integration tests' own Neo4j (D-58)
cd backend && uv run pytest
cd backend && uv run pytest -m live          check the real language model; needs Ollama running on Windows
cd backend && uv run ruff check . && uv run ruff format .
cd backend && uv run mypy
cd model_service && uv run pytest            test without the real models; lint and mypy as in backend/
cd model_service && uv run pytest -m live    check the real models in the running container
cd frontend && npm ci                        install the packages that package-lock.json lists
cd frontend && npm run build && npm start    build the web pages and serve them at http://localhost:3000; needs the API
cd frontend && npm run dev                   the same while changing the pages; takes about 1 GB of memory
cd frontend && npm run lint                  npm run format repairs the layout
cd frontend && npm test
cd backend && uv run python -m scripts.seed_hierarchy ../data/seed/hierarchy.toml
cd backend && uv run python -m scripts.set_demo_passwords
cd backend && uv run python -m scripts.check_demo_token     check the demo organization token
cd backend && uv run python -m scripts.publish_demo_repos ../data/demo_repos/payment-service   publish a demo repository story
cd backend && uv run python -m scripts.seed_demo_projects ../data/seed/projects.toml   add the demo projects and link their repositories
cd backend && uv run python -m scripts.search_as_user rohan.das@technova.test "How does login work?"   search as a demo person
cd backend && uv run python -m scripts.show_project_facts rohan.das@technova.test "auth service"   print a project's facts as a demo person sees them
cd backend && uv run python -m scripts.rebuild_graph        empty the knowledge graph and fill it from PostgreSQL
cd backend && uv run python -m scripts.show_project_graph nisha.kapoor@technova.test "crop prediction"   print what surrounds a project and what it shares
cd backend && uv run python -m scripts.measure_search meera.krishnan@technova.test ../evaluation/benchmark/search_questions.jsonl   measure the search
cd backend && uv run python -m scripts.ask_model "Say hello in five words."   send the language model one sentence
cd backend && uv run python -m scripts.show_plan rohan.das@technova.test "Who works on the auth service?"   print how a question is planned
cd backend && uv run python -m scripts.measure_planner meera.krishnan@technova.test ../evaluation/benchmark/planner_questions.jsonl   measure the Planner
cd backend && uv run python -m scripts.show_evidence rohan.das@technova.test "How does login work?"   print the evidence for a question
cd backend && uv run python -m scripts.ask_as_user rohan.das@technova.test "How does login work?"   ask a question as a demo person; more questions make a conversation
ollama create enterprisemind:4b -f training/Modelfile      (PowerShell)
nvidia-smi                                   check the GPU is visible in WSL2
```

Update this section when commands change.

## Coding conventions

The code is read by examiners who will ask Apurva to explain it. Write it the way a careful, experienced developer would write it by hand: plain, consistent, and no more than the task needs.

### General

- Small modules with one clear job. Aim for files under about 250 lines and functions under about 40 lines. Split when a function needs a comment to explain its sections.
- Names say what things are: `repository_id`, `access_scope`, `detect_datasets`, `build_evidence_pack`. No abbreviations beyond common ones (`id`, `url`, `db`). No generic names such as `data`, `info`, `helper`, `utils`, `manager`, `handle_stuff`.
- One way of doing each thing across the codebase. Match existing patterns before introducing a new one.
- Write the simplest code that meets the requirement. No speculative options, plugin systems, abstract base classes with one implementation, or configuration nobody asked for.
- Delete dead code; do not comment it out.

### Comments and docstrings

- Comment only to explain *why*: a non-obvious decision, a GitHub API quirk, a permission rule, a workaround with a link. Do not narrate what the next line does.
- Docstrings on public functions in `retrieval`, `agents`, `auth` and `analysis`, one or two sentences. No docstrings that repeat the function name or list every parameter type already in the signature.
- No banner comments, ASCII art, section dividers (`# ====`), emoji, or decorative headers in code, logs or commit messages.
- No "TODO" without a reason and an issue reference. No placeholder text such as "Implementation goes here".
- Do not leave notes addressed to a reader ("Note: this function...", "Here we...", "Let's...").

### Python

- Type hints everywhere; `from __future__ import annotations` not needed on 3.11.
- Pydantic models for API input/output and event payloads; SQLAlchemy models for tables; plain dataclasses for internal values.
- `async` for I/O paths (API, workers, clients). Keep CPU-heavy parsing synchronous and simple.
- Errors: raise specific exceptions (`RepositoryNotFound`, `ScopeRequired`, `RateLimitExhausted`) defined near where they belong. Catch only what you can handle. No bare `except`, no `except Exception: pass`.
- Logging with the standard `logging` module, one logger per module (`logger = logging.getLogger(__name__)`), short factual messages with ids: `logger.info("synced repository %s at %s", repository_id, head_sha)`. No `print` outside scripts.
- Configuration only through `app/config.py`. No magic numbers in logic; name them as module-level constants.
- Imports: standard library, third party, local, separated by blank lines (ruff handles order).

### TypeScript / React

- Function components, typed props, no `any`.
- Data fetching through `lib/api/` only; components never call `fetch` directly.
- One component per file, file name matches component name (`ProjectCard.tsx`).
- A test stands next to its file (`session.test.ts`). Node.js runs it without a build, so the files that a test loads import each other by relative path with `.ts`.
- UI text is plain and specific ("Last synced 5 minutes ago", "Not in your access scope"). No exclamation marks, no emoji.

### SQL, Cypher and prompts

- SQL and Cypher templates live in `sql_templates.py` and `cypher_templates.py` as named constants with bound parameters. Every template that returns knowledge includes the scope parameter (`:team_ids` / `$team_ids`).
- Prompts live in `app/llm/prompts/` as files, not inline strings. Keep them short and specific.

### Tests

- Every retrieval function has a test that proves it returns nothing out of scope, including a supervisor with two teams seeing both and nothing else.
- Every manifest parser and the dataset detector have tests with small fixture files in `tests/fixtures/`. Fixture files end in `.fixture` (`package.json.fixture`, `train_model.py.fixture`), so GitHub's dependency graph does not take them for this repository's manifests, and ruff and mypy do not check them as code. The analysis leaves test folders out of technologies and datasets (SRS D-46), so fixtures never count as this repository's own.
- Test names describe behaviour: `test_member_cannot_see_other_team_project`.
- No tests that only assert a mock was called.

## Git and commits

- Conventional Commits: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `build:`, with an optional scope, for example `feat(analysis): detect datasets from pandas loaders`.
- Subject in the imperative, lower case after the type, no trailing period, under 72 characters. Body only when the reason is not obvious.
- One logical change per commit. Do not mix formatting changes with behaviour changes.
- Work on a branch per feature (`feat/dataset-detector`). Never commit secrets; `.env` is git-ignored and `.env.example` lists every variable.

## How to work with Apurva

- Before a multi-file change, describe the plan in a few lines and wait for a go-ahead.
- Work in small steps that can be run and reviewed. After each step, say what to run to check it.
- Explain non-obvious code in the chat, not in comments, so Apurva can learn it and explain it in the viva.
- If a requirement is unclear, ask one specific question instead of guessing.
- When the hardware budget, rate limits or a decision in the SRS would be affected, say so before coding.
