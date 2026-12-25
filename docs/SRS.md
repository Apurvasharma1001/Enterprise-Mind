# Software Requirements Specification

**EnterpriseMind: An Agentic AI Digital Twin for Organizational Intelligence**

| Field | Value |
|---|---|
| Document | Software Requirements Specification (structure follows IEEE 830 / ISO/IEC/IEEE 29148) |
| Version | 1.30 (D-60 added: the Planner Agent) |
| Date | 2026-12-26 |
| Author | Apurva (B.Tech final-year major project, solo developer) |
| Status | Draft for Phase 1 review |

Status labels used throughout: **[P1]** built and demonstrated in Phase 1, **[P2]** built in Phase 2 (final submission), **[Future]** designed for but not promised.

---

## Table of contents

1. Introduction
2. Overall description
3. System architecture
4. Specific requirements (functional)
5. Non-functional requirements
6. Data requirements
7. Model and fine-tuning requirements
8. External interface requirements
9. Evaluation and acceptance
10. Phase plan
11. Decisions log
12. Appendix A: Demo question catalogue
13. Appendix B: Hardware budget
14. Appendix C: Traceability matrix

---

## 1. Introduction

### 1.1 Purpose

This document specifies the requirements for EnterpriseMind, an event-driven Organizational Digital Twin of an organization's technical and project ecosystem. It is written for the project guide, the evaluation panel, and the developer. It records what the system must do, the constraints it must respect, and every design decision taken so far (Section 11).

### 1.2 Scope

EnterpriseMind models an organization as a hierarchy of people (Org Manager, Department, Supervisor, Team, Member) and the projects they work on. Members link the public GitHub repositories of their projects to their profile. The system ingests those repositories through the GitHub REST API and `git`, extracts structured facts, relationships and semantic content, and stores them in PostgreSQL, Neo4j and Qdrant. Users then ask questions in natural language and receive evidence-grounded answers, restricted to what their position in the hierarchy allows them to see.

The language model runs locally. It is an open-source pretrained model fine-tuned for this system's tasks. No hosted LLM API is used anywhere.

**In scope (this version):** GitHub as the only source, public repositories only, the five-level hierarchy, permission-aware retrieval, Hybrid Graph RAG, a multi-agent query pipeline, event-driven re-sync on push, a fine-tuned local model, and a web UI.

**Out of scope (this version):** Jira, Slack/Teams, Confluence/Notion, meeting transcripts, private repositories, and any monitoring of individuals' devices or behaviour. These remain in the long-term vision of the original brief and are listed as [Future].

### 1.3 Definitions and terminology

| Term | Meaning in this document |
|---|---|
| Organizational Digital Twin | A digital representation of an organization's technical, project, knowledge and dependency ecosystem. It is not a twin of employees. |
| Hybrid Graph RAG | Retrieval that combines semantic (dense vector), lexical (BM25), structured (SQL) and graph (Cypher) retrieval, followed by fusion, reranking and grounded generation. |
| Permission-aware retrieval | Every retrieval query is restricted to the requesting user's access scope before it runs, so out-of-scope data never reaches the model. |
| Access scope | The set of teams whose data a user may see, derived from their hierarchy position. |
| Knowledge Maintenance Agent | The component that applies repository changes to the knowledge stores. It updates stores; it does not retrain the model. |
| Knowledge concentration risk | A repository or technology where the evidence of experience is held by very few contributors. |
| Contributors with strong evidence of relevant technical experience | The phrase used instead of "the expert" when experience is inferred from commits, files and manifests. |
| Evidence | A citable unit: a file path and line range, a commit, an issue/PR, a manifest entry, or a database fact. |
| Teacher model | A larger local model used offline only to help generate synthetic training data. |
| QLoRA | Fine-tuning low-rank adapters on top of a 4-bit quantized base model. |

Terms avoided by design: "employee surveillance", "employee digital twin", "the expert" (for inferred experience), "employee knowledge risk", "Learning Agent".

### 1.4 References

1. Original project brief, `description-full.md` (project files).
2. GitHub Docs, *Rate limits for the REST API* (5,000 requests/hour per authenticated user or app installation; 900 points/minute secondary limit; 100 concurrent requests).
3. Unsloth Docs, *Unsloth requirements* (QLoRA minimum VRAM: 3B about 3.5 GB, 7B about 5 GB, 8B about 6 GB; Blackwell/RTX 50 needs CUDA 12.8+).
4. Unsloth Docs, *Qwen3.5 fine-tuning* (QLoRA not recommended for Qwen3.5; bf16 LoRA for 4B needs about 10 GB).
5. Qwen model cards: Qwen3-4B-Instruct-2507, Qwen2.5-7B-Instruct.
6. BAAI model cards: bge-base-en-v1.5, bge-reranker-base.
7. IEEE Std 830-1998 and ISO/IEC/IEEE 29148:2018.

### 1.5 Document overview

Section 2 describes the product and its users. Section 3 gives the architecture and agent design. Sections 4 to 8 list requirements with IDs. Section 9 defines how the system will be evaluated. Section 10 is the phase plan, including the recommended Phase 1 scope. Section 11 is the decisions log.

---

## 2. Overall description

### 2.1 Product perspective

EnterpriseMind is a self-hosted web application. In development and for the demo it runs on one laptop (RTX 5070 Laptop GPU, 8 GB VRAM, 16 GB RAM) using Docker Compose for the data services and Ollama on the host for the language model. The design keeps the server/browser split from the original brief, so it can later move to a dedicated server without code changes.

### 2.2 Product functions (summary)

1. Manage the organization hierarchy and user accounts.
2. Let members maintain a profile and link GitHub repositories to projects.
3. Ingest repositories: metadata, file tree, code, README/docs, manifests, datasets, commits, issues, pull requests and releases.
4. Re-sync automatically on push and on demand through a Resync button.
5. Build and maintain the organizational knowledge graph, the structured catalogue and the semantic index.
6. Answer natural-language questions with cited evidence, restricted to the user's access scope.
7. Show project pages, the hierarchy, a scoped knowledge graph view and the agent execution trace.
8. [P2] Report knowledge health: documentation gaps, single-contributor repositories (knowledge concentration risk), stale projects.

### 2.3 User classes

| Role | Description | Access scope |
|---|---|---|
| Org Manager | Head of the organization. Manages departments and global settings. | All teams in the organization. |
| Department Head | Represents a department (the "Department" level of the hierarchy). | All teams in their department. |
| Supervisor | Supervises one or more teams inside a department. | All teams under them, and only those. |
| Member | Belongs to exactly one team. Links repositories, asks questions. | Their own team. |
| System Admin | Technical operator (can be the Org Manager in the demo). | Configuration only; no extra data access. |

### 2.4 Operating environment

- Host OS: Windows (confirmed). Data services run in Docker Desktop on the WSL2 backend; Python tooling for the model service and fine-tuning runs inside a WSL2 Ubuntu 24.04 distribution; Ollama runs as the native Windows app. Layout in Section 3.6.
- GPU: NVIDIA RTX 5070 Laptop, 8 GB GDDR7, Blackwell. Requires a recent driver and CUDA 12.8 or newer for PyTorch/Unsloth.
- RAM: 16 GB system memory shared by Windows, Docker Desktop (WSL2), Ollama, the model service and the browser.
- Clients: any modern browser.

### 2.5 Design and implementation constraints

| ID | Constraint |
|---|---|
| C-1 | No hosted LLM APIs or API keys for language models (faculty rule). All models run locally from open weights. |
| C-2 | A fine-tuned model is mandatory. |
| C-3 | 8 GB VRAM and 16 GB RAM on a single laptop. |
| C-4 | GitHub REST API budget of 5,000 requests per hour per token. |
| C-5 | Public repositories only in this version. No HTML scraping of github.com. |
| C-6 | Solo developer. |
| C-7 | Code must be clean, well structured and explainable line by line by the developer during evaluation. |
| C-8 | The development and demo machine runs Windows. Every component must run either natively on Windows or inside WSL2/Docker Desktop. |

### 2.6 Assumptions and dependencies

- Members link repositories they have the right to share with the organization. Public repositories are already public on GitHub, but the organizational metadata (who works on what, project status, team structure) is private to the organization and is what access control protects.
- A GitHub personal access token (classic or fine-grained, read-only public access) is available to the server. This is a GitHub token, not an LLM key, and is allowed.
- Webhooks need a publicly reachable URL. On a laptop this is provided by a tunnel (for example cloudflared or smee.io) during the demo.
- Webhooks can only be created on repositories or organizations where the installer has admin rights. Repositories without a webhook fall back to scheduled polling plus the Resync button (D-07).

---

## 3. System architecture

### 3.1 High-level view

```
 Browser (Next.js)
     |  HTTPS + JWT
     v
 FastAPI backend --------------------------------------------+
   |-- Auth + Access Guard (computes access scope)            |
   |-- REST API: hierarchy, profiles, projects, repos, ask    |
   |-- Agent workflow (LangGraph)                             |
   |-- Webhook receiver  -----> Kafka (events) <---- Resync   |
   |                              |                           |
   |              +---------------+---------------+           |
   |              v               v               v           |
   |        sync-worker     analysis-worker   index-worker    |
   |        (git, REST)     (manifests,       (Qdrant,        |
   |                         datasets, files)  Neo4j, PG)     |
   |                                                          |
   |   PostgreSQL     Neo4j        Qdrant         Redis       |
   |   (facts)        (graph)      (dense+BM25)   (cache,     |
   |                                               sessions,  |
   |                                               rate limit)|
   +---------------------------------------------------------+
            |                                  |
            v                                  v
   Ollama (host GPU): fine-tuned        Model service (GPU/CPU):
   EnterpriseMind model (Qwen3-4B)      bge-base embeddings,
                                        bge-reranker-base
```

### 3.2 Knowledge stores

| Store | Holds | Why this store |
|---|---|---|
| PostgreSQL | Organization, users, hierarchy, projects, repositories, files, technologies, dependencies, datasets, contributors, commits summary, issues/PRs, sync jobs, chat history, audit log. | Exact facts, counts, joins, transactions. |
| Neo4j (Community) | A copy of the facts as a graph: people, teams, projects, repositories, files, technologies and datasets, and how they connect (D-58). | Multi-hop questions ("which teams share a library with project X"), expertise paths, dependency impact. |
| Qdrant | Chunks of code, README and docs, and from Phase 2 of issues, PRs and releases (D-52), with dense vectors (bge-base, 768-d), sparse BM25 vectors and the repository each chunk comes from. | Semantic and keyword search in one query, limited to the repositories in scope. |
| Redis | Sessions, short-term conversation memory, query cache, rate limits for Resync and the API, pub/sub for live sync status (D-45). | Speed and temporary state only. |

### 3.3 Event-driven ingestion (Kafka)

Kafka runs as a single broker in KRaft mode (no ZooKeeper).

| Topic | Producer | Consumer | Payload (key fields) |
|---|---|---|---|
| `github.push.received` | Webhook receiver | sync-worker | repo_id, before_sha, after_sha, delivery_id |
| `repo.sync.requested` | Repository linked to a project, `scripts/request_sync.py`, Resync button, scheduler | sync-worker | repo_id, sync_job_id |
| `repo.snapshot.ready` | sync-worker | analysis-worker | repo_id, sync_job_id, head_sha |
| `repo.analysis.ready` | analysis-worker | index-worker | repo_id, sync_job_id, head_sha (the extracted facts are in PostgreSQL) |
| `knowledge.updated` | index-worker | insight-worker [P2]; the UI's live sync status comes over Redis pub/sub instead (D-45) | repo_id, sync_job_id, head_sha, chunk_count (the chunks that the search index holds for the repository, D-55) |
| `*.dlq` | any worker on repeated failure | developer / admin screen | original event, error |

Rules: every event names its sync job, whose status records the stage the job has reached; the job is saved before its sync request is sent (D-42). A worker handles a job only at its own stage; a worker that finds the job past it skips the work and sends the next event again (D-41). A job is closed as replaced when a newer job of its repository has reached the job's stage or a later one, and a job shows its outcome on the repository only when every newer job of the repository has failed (D-43, D-44). Every sync recomputes the repository's facts from the whole checkout (D-43). Indexing is the incremental part: the index-worker cuts the files of the job's commit again, compares the chunks with those in the index, embeds only the new ones and deletes those that the files no longer give (FR-19, D-55). Then it copies the repository's facts into the knowledge graph (D-58). How topics are created, how events are sent and how workers retry and use the dead-letter topics is in D-40. After each commit that changes a repository's sync status or synced commit, the API or the worker announces the repository on Redis, and `GET /api/events/sync` sends it, read with each user's scope, to the user's open stream (D-45).

### 3.4 Agent design

The agent roster from the original brief is kept and adjusted for accuracy on a small local model (see D-15 and D-16). The principle: **the language model plans and writes; deterministic tools fetch facts.** The model never writes raw SQL or Cypher.

**Query-time agents (LangGraph workflow):**

| # | Agent | Uses LLM | Responsibility | Status |
|---|---|---|---|---|
| 0 | Access Guard | No | Resolves the user's access scope (team IDs) from the JWT and hierarchy. Attaches it to the workflow state. Every tool refuses to run without it. | [P1] |
| 1 | Planner Agent | Yes (fine-tuned) | Says which of nine topics a question is about and which project it names, as a JSON plan that code checks. Each topic stands for one query or search (D-60). From Phase 2 also person, technology and time range. | [P1] |
| 2 | Structured Data Agent (new) | No | Runs parameterized SQL templates for facts: status, completion signals, people, technologies, datasets and files. Fixed rules turn them into activity and an estimate of completion (D-57). | [P1] |
| 3 | Research Agent | No | Hybrid search in Qdrant (dense + BM25, fused with reciprocal rank fusion), then cross-encoder reranking as a second vote on the order (D-56). | [P1] |
| 4 | Knowledge Graph Agent | No | Runs parameterized Cypher templates: what surrounds a project, and which technologies and datasets it shares with other projects (D-58); from Phase 2 also expertise paths. | [P1] |
| 5 | Memory Agent | Yes (light) | Keeps conversation context in Redis, resolves follow-ups ("what about its datasets?"), stores session summaries. | [P1] basic, [P2] summaries |
| 6 | Reasoning Agent | Yes (fine-tuned) | Writes the answer from the evidence pack only, with inline citations [E1], [E2]. Says clearly when evidence is missing. | [P1] |
| 7 | Verification Agent (promoted to core) | Partly | Checks each citation exists in the evidence pack, numbers match the structured facts, and no entity outside scope appears. Asks the Reasoning Agent to revise once if a check fails. Absorbs the former Citation Agent. | [P2] (simple citation check in [P1]) |

**Ingestion-time agents (Kafka consumers):**

| Agent | Uses LLM | Responsibility | Status |
|---|---|---|---|
| Repository Analysis Agent (new) | Yes, for summaries only | Parses manifests, detects technologies and datasets, builds the file inventory, reads the README's checklist (D-57), writes a short repository summary. | [P1] rule-based, [P2] LLM summary |
| Knowledge Maintenance Agent (kept) | No | Applies changes to PostgreSQL, Qdrant and Neo4j: replaces the facts, adds new chunks, deletes those of changed and removed files, copies the facts into the graph (D-58). | [P1] |
| Insight Agent (renamed from Recommendation and Monitoring agents) | Optional | Computes knowledge health: documentation gaps, single-contributor repositories, stale projects, shared-dependency hotspots. | [P2] |

**Query workflow:**

```
User question
  -> Access Guard (scope)
  -> Memory Agent (resolve follow-up, add context)
  -> Planner Agent (topics + project + what to look for)
  -> [Structured Data | Research | Knowledge Graph] in parallel, all scope-filtered
  -> Evidence pack (deduplicated, reranked, numbered E1..En, token-budgeted)
  -> Reasoning Agent (grounded answer with citations)
  -> Verification Agent (check, revise once if needed)
  -> Answer + citations + agent trace -> UI
```

### 3.5 Permission model

- Each user has a role and a position: `team_id` for members, `department_id` for department heads and supervisors (a supervisor's teams are the teams whose `supervisor_id` names them, D-32), `org_id` for the org manager.
- The Access Guard turns this into `scope.team_ids`.
- A repository is visible to the teams whose projects link it. Only PostgreSQL stores this; the search index names the repository of each chunk but no team (D-55).
- PostgreSQL queries join through `project_repositories -> projects -> teams` and filter by `team_id = ANY(:team_ids)`.
- Before each search, PostgreSQL lists the repositories that `scope.team_ids` reaches at that moment, and the Qdrant query always includes a payload filter that `repository_github_id` is one of them. An empty list finds nothing.
- Cypher templates always include `WHERE t.id IN $team_ids` on the team node reached from the project. They also pass only through the projects, repositories and people that PostgreSQL lists for the user at that moment, because the graph can be behind (D-58).
- A question about something outside scope gets a neutral reply ("I can't find that within your access scope") that does not confirm the item exists.
- Every question, its scope and the item IDs returned are written to an audit log so leakage can be tested.

### 3.6 Deployment on Windows

| Component | Where it runs | Notes |
|---|---|---|
| PostgreSQL, Neo4j, Qdrant, Redis, Kafka | Docker Desktop (WSL2 backend) | Named Docker volumes, not bind mounts on `C:`, for disk speed. Kafka runs only in a container: Apache Kafka does not support Windows as a native platform. Kafka advertises two listeners: one for containers (`kafka:9092`) and one for the host (`localhost:9094`). |
| Backend API and workers | Docker Desktop, or a WSL2 virtual environment during development | Reach Ollama at `http://host.docker.internal:11434` from a container, and at `http://localhost:11435` from WSL2, where the container `ollama-proxy` passes the connection on (D-59). Git clones are kept in the folder `CLONES_PATH` names: a Docker volume in Docker, and a folder on the WSL2 disk outside the repository during development (D-42). The API needs Kafka running to start. |
| Model service (embeddings, reranker) | Docker Desktop with GPU access (NVIDIA through WSL2) | Needs a PyTorch build for CUDA 12.8+ (Blackwell). The Windows NVIDIA driver provides CUDA inside WSL2; no Linux GPU driver is installed. The image holds both models. Containers reach the service at `http://model-service:8001`, code in WSL2 at `http://localhost:8001` (D-53). |
| Ollama (LLM) | Native Windows app | Uses the GPU directly. Answers only on Windows itself, at `127.0.0.1:11434`. Its RAM sits outside the WSL2 memory cap. vLLM is not used because it has no native Windows support. |
| Fine-tuning (Unsloth) | WSL2 Ubuntu 24.04 with Python venv and CUDA 12.8+ toolkit | WSL2 is the most reliable path for Unsloth and bitsandbytes on Windows. Docker Desktop and Ollama are stopped during training. |
| Frontend (Next.js) | WSL2 during development, Docker for the demo | Source code lives in the WSL2 file system (`~/enterprisemind`), not under `/mnt/c`, so hot reload and git stay fast. |
| Webhook tunnel | cloudflared (Windows or container) | Exposes only `/api/webhooks/github`. |

Memory: `%UserProfile%\.wslconfig` caps WSL2 (which hosts Docker Desktop) at 8 GB with 4 GB swap; each container has a memory limit in `docker-compose.yml`. The repository uses `.gitattributes` with `* text=auto eol=lf` so shell scripts and Dockerfiles keep Unix line endings.

---

## 4. Specific requirements (functional)

Priority: **M** must, **S** should, **C** could.

### 4.1 Accounts, hierarchy and profiles

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-01 | The system shall authenticate users with email and password and issue a signed JWT access token (short-lived) and refresh token. | M | P1 |
| FR-02 | The Org Manager shall create and edit departments, teams, supervisors and members, and assign each member to exactly one team. | M | P1 |
| FR-03 | The system shall support bulk-loading the hierarchy from a seed file (TOML) for the demo. | M | P1 |
| FR-04 | Each user shall have a profile linked to their hierarchy position, showing name, role, team, department and their projects. | M | P1 |
| FR-05 | A member shall add a project to their team and link one or more GitHub repository URLs to it. | M | P1 |
| FR-06 | On linking, the system shall validate the URL, confirm through the GitHub API that the repository exists and is public, and reject private or invalid repositories with a clear message. | M | P1 |
| FR-07 | A member shall add other team members to a project as project members. | M | P1 |
| FR-08 | A member may optionally store their GitHub username and commit emails on their profile so their contributions can be matched. | S | P1 |
| FR-09 | Projects shall have a declared status (planned, in progress, completed, on hold) and an optional declared progress percentage, editable by project members and their supervisor. | M | P1 |

### 4.2 Ingestion and synchronization

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-10 | The system shall ingest a linked repository using the GitHub REST API (metadata, languages, contributors, issues, pull requests, releases, milestones) and `git clone --filter=blob:none` (files and history). It shall not scrape HTML. | M | P1 |
| FR-11 | The system shall skip vendored and generated content (for example `node_modules`, `venv`, `dist`, `build`, minified files), binary files, and files over 1 MB, and shall cap repository size (default 300 MB). | M | P1 |
| FR-12 | The system shall extract technologies from manifests (`requirements.txt`, `pyproject.toml`, `package.json`, `pom.xml`, `build.gradle`, `go.mod`, `Cargo.toml`, `Dockerfile`, `docker-compose.yml`) and from the GitHub languages API, recording the evidence file for each. | M | P1 |
| FR-13 | The system shall detect datasets used by a repository from data files (`.csv`, `.parquet`, `.json` data folders, `.xlsx`), loader calls (for example `read_csv`, `load_dataset`, `torchvision.datasets`, `kaggle datasets download`), DVC and Git LFS pointers, and README mentions, recording path and line as evidence. | M | P1 |
| FR-14 | The system shall build a file inventory (path, language, size, last commit, last author) and chunk source and documentation files for indexing. | M | P1 |
| FR-15 | The system shall record contributions per person and repository (commit count, first and last commit date, files touched) and match commit identities to profiles where possible. | M | P1 |
| FR-16 | The system shall receive GitHub `push` webhooks (from a GitHub App or an organization webhook), verify the `X-Hub-Signature-256` HMAC, and publish a sync event. | M | P1 |
| FR-17 | The system shall offer a Resync button on project and repository pages. It shall be rate-limited to one request per repository per minute. | M | P1 |
| FR-18 | For repositories without a webhook, the system shall poll on a schedule (default every 6 hours) using conditional requests (ETag) so unchanged repositories cost no primary rate-limit budget. | S | P1 |
| FR-19 | Re-sync shall be incremental: only new and changed chunks are embedded, and what changed or deleted files no longer give is removed from Qdrant and Neo4j. | M | P1 |
| FR-20 | The UI shall show sync status per repository (queued, syncing, indexed, failed, last synced commit and time) with live updates. | M | P1 |
| FR-21 | The system shall respect GitHub rate limits by reading `x-ratelimit-remaining` and pausing workers before the budget runs out. | M | P1 |
| FR-22 | The Repository Analysis Agent shall generate a short summary of each repository (purpose, main components, how to run) from README, manifests and file tree. | S | P2 |

### 4.3 Question answering

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-30 | Users shall ask questions in natural language in an Ask page and receive streamed answers. | M | P1 |
| FR-31 | Every factual statement in an answer shall cite at least one evidence item, and each citation shall link to its source (GitHub file and line range, commit, issue/PR, or project page). | M | P1 |
| FR-32 | The system shall answer project availability and status questions: active or archived, last commit, last push, last sync, open issues, latest release, declared status. | M | P1 |
| FR-33 | The system shall answer completion questions with an evidence-based estimate that combines declared status/progress, closed vs open milestones and issues, and README checklist items, and shall name the latest release (D-57). It shall show the signals used and never present the estimate as an exact measurement. | M | P1 |
| FR-34 | The system shall answer which technologies, frameworks and libraries a project uses, with the manifest or file as evidence. | M | P1 |
| FR-35 | The system shall list all members of a project: declared project members and matched GitHub contributors, marking which is which. | M | P1 |
| FR-36 | The system shall answer which code files are used for a feature or purpose (for example "which files handle login"), and list files by language or folder. | M | P1 |
| FR-37 | The system shall answer which datasets a project uses, with path or loader line as evidence. | M | P1 |
| FR-38 | The system shall answer expertise questions as "contributors with strong evidence of relevant technical experience", ranked by evidence (commits touching relevant files, manifests, recency), showing the evidence. | M | P2 |
| FR-39 | The system shall answer cross-project questions: which projects use a library or dataset, which teams share dependencies, which projects are similar to a description. | S | P2 |
| FR-40 | The system shall answer change questions: what changed in a project since a date or the last sync, summarised from commits and PRs. | S | P2 |
| FR-41 | The system shall answer documentation-gap questions: projects without README, setup steps, licence or tests. | S | P2 |
| FR-42 | The system shall answer knowledge concentration risk questions: repositories or technologies where nearly all commits come from one contributor. | S | P2 |
| FR-43 | The system shall support follow-up questions in the same conversation using the Memory Agent. | M | P1 |
| FR-44 | When evidence is insufficient, the system shall say so and suggest what is missing (for example "no dependency manifest found"). | M | P1 |
| FR-45 | Users shall rate answers (helpful / not helpful with optional comment); ratings are stored for evaluation. | S | P1 |
| FR-46 | The UI shall show suggested questions based on the user's scope (their projects). | C | P2 |

### 4.4 Access control

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-50 | The Access Guard shall compute the user's scope before any retrieval: Org Manager = all teams; Department Head = teams in the department; Supervisor = every team they supervise (one or more), and no other team; Member = own team. | M | P1 |
| FR-51 | Every retrieval tool (SQL, Cypher, Qdrant) shall require the scope as a parameter and refuse to run without it. | M | P1 |
| FR-52 | Answers about out-of-scope items shall not reveal their existence, names, members or content. | M | P1 |
| FR-53 | The system shall log every question with user, scope and returned item IDs to an audit table. | M | P1 |
| FR-54 | Write operations (editing hierarchy, linking repositories, editing project status) shall be authorized by role: members edit their team's projects; supervisors their teams; department heads their department; Org Manager everything. | M | P1 |

### 4.5 User interface

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-60 | Dashboard: projects in scope with status, last sync, technologies, recent activity. | M | P1 |
| FR-61 | Organization explorer: hierarchy tree limited to the user's scope. | M | P1 |
| FR-62 | Project page: members, repositories, technologies, datasets, file tree, status and completion card with evidence, Resync button. | M | P1 |
| FR-63 | Ask page: chat, streamed answers, clickable citations, evidence side panel. | M | P1 |
| FR-64 | Agent execution view: per answer, the steps taken (planner output, tools called, items retrieved, verification result, timings). | M | P1 |
| FR-65 | Knowledge graph view: interactive, scope-filtered graph around a selected project, person or technology. | S | P1 |
| FR-66 | Knowledge health page: documentation gaps, knowledge concentration risk, stale projects. | S | P2 |
| FR-67 | Admin page: users and hierarchy management, sync job monitor, dead-letter events. | M | P1 basic |

---

## 5. Non-functional requirements

| ID | Category | Requirement | Target |
|---|---|---|---|
| NFR-01 | Security | Zero unauthorized items in retrieved context in the leakage test suite (Section 9.3). | 0 leaks |
| NFR-02 | Security | Passwords hashed with Argon2id; JWT signed (HS256 in P1, RS256 if Keycloak is added); webhook HMAC verified. | Always |
| NFR-03 | Privacy | Only professional repository data is processed. No device, keystroke, browsing or private-file data. | Always |
| NFR-04 | Performance | Median answer latency for single-project questions on the demo laptop. | ≤ 8 s to full answer, first token ≤ 3 s |
| NFR-05 | Performance | Structured questions served from cache on repeat. | ≤ 300 ms |
| NFR-06 | Freshness | Time from push to updated answers for a small change (≤ 20 files), with webhook. | ≤ 2 min |
| NFR-07 | Capacity | Final demo dataset: 100 users, 150 repositories (D-18). | Supported |
| NFR-08 | Resource | Total VRAM at query time within 8 GB with headroom. | ≤ 7 GB |
| NFR-09 | Resource | Docker services within a fixed memory budget (Appendix B). | ≤ 6 GB |
| NFR-10 | Reliability | Workers are idempotent and retry with backoff; failed events go to a dead-letter topic. | Always |
| NFR-11 | Maintainability | Code follows the conventions in `CLAUDE.md`: typed Python, small modules, tests for retrieval and permissions, linting in CI. | Always |
| NFR-12 | Explainability | Every answer exposes its evidence and agent trace. | Always |
| NFR-13 | Portability | Whole stack starts with `docker compose up` plus Ollama on the host. | Always |
| NFR-14 | Honesty | No fabricated numbers in answers or in the report; completion is always labelled as an estimate. | Always |

---

## 6. Data requirements

### 6.1 PostgreSQL schema (main tables)

| Table | Key columns |
|---|---|
| `organizations` | id, name |
| `departments` | id, organization_id, name |
| `teams` | id, department_id, name, supervisor_id (a supervisor of the same department) |
| `users` | id, email, password_hash (nullable), full_name, role, team_id (nullable), department_id (nullable; set for department heads and supervisors; one active head per department), github_username, is_active |
| `user_commit_identities` | email (lower case; the key, so an address belongs to one user), user_id |
| `projects` | id, team_id, name (unique within the team), description, declared_status (planned, in_progress, completed, on_hold; default planned), declared_progress (0 to 100, nullable), created_by |
| `project_members` | project_id, user_id (an active member of the project's team) |
| `repositories` | id, github_id (GitHub's repository id, unique), owner, name, url, default_branch, is_archived, pushed_at, stars, license, size_kb, languages (GitHub's languages, most code first; D-42), last_synced_sha and last_synced_at (the commit whose facts are stored and whose files are in the search index, and when the index-worker recorded it; D-44, D-55), sync_status (queued, syncing, indexed, failed; default queued; set by the newest job that has not failed, D-44), etag |
| `project_repositories` | project_id, repository_id |
| `repo_files` | id, repository_id, path, language, size_bytes, last_commit_sha, last_author_email |
| `technologies` | id, name, category (language, framework, library, tool, database); unique by name and category |
| `repo_technologies` | repository_id, technology_id, version, source (manifest, languages_api, import), evidence_path |
| `datasets` | id, name, kind (local_file, hub, kaggle, url, library); unique by kind and name |
| `repo_datasets` | repository_id, dataset_id, evidence_path, evidence_line (nullable), detection_rule |
| `contributors` | id, repository_id, git_name, git_email, github_login, user_id (nullable; the user matched by commit email, then by GitHub login, kept current when profiles change, D-43), commit_count, first_commit_at, last_commit_at |
| `contributor_files` | id, contributor_id, path, times (the contributor's commits that changed the file), last_at; for FR-15 and the graph's `MODIFIED` edges (D-41) |
| `issues` | id, repository_id, number, is_pull_request, title, state, created_at, closed_at, milestone (its title) |
| `readme_checklist_items` | id, repository_id, path, line, text, is_done; from the README in the top folder (D-57) |
| `releases` | id, repository_id, tag, published_at |
| `milestones` | id, repository_id, title (unique in the repository), state, open_issues, closed_issues, due_on (D-41) |
| `sync_jobs` | id, repository_id, reason (linked, resync), status (syncing, analyzing, indexing, succeeded, failed; D-41), started_at, finished_at, head_sha, error |
| `chat_sessions`, `chat_messages` | conversation history |
| `answer_citations` | message_id, evidence_type, evidence_ref |
| `answer_feedback` | message_id, rating, comment |
| `audit_log` | id, user_id, question, scope_team_ids, returned_item_ids, created_at |

### 6.2 Knowledge graph (Neo4j)

The graph is a copy of what PostgreSQL holds. It is updated after each sync and each edit, and can be built again at any time (D-58).

**Nodes:** `Department`, `Team`, `Person`, `Project`, `Repository`, `File`, `Technology`, `Dataset`. Each has the `id` of its row in PostgreSQL and a `name`; a `File` has a `path` instead. A `Technology` also has its `category` (language, framework, library, tool, database) and a `Dataset` its `kind`.

**Relationships:**

```
(Person)-[:MEMBER_OF]->(Team)-[:PART_OF]->(Department)
(Person)-[:SUPERVISES]->(Team)
(Person)-[:HEADS]->(Department)
(Team)-[:OWNS]->(Project)
(Person)-[:WORKS_ON]->(Project)
(Project)-[:HAS_REPOSITORY]->(Repository)
(Repository)-[:CONTAINS]->(File)
(Repository)-[:USES {version, path}]->(Technology)
(Repository)-[:USES_DATASET {path, line}]->(Dataset)
(File)-[:IMPORTS]->(Technology)                     from Phase 2 (D-52)
(Person)-[:CONTRIBUTED_TO {commits, first_at, last_at}]->(Repository)
(Person)-[:MODIFIED {times, last_at}]->(File)
```

`path` and `line` name the place that shows the use, so something that two files show has two such relationships. The people are the users of the system; other authors of commits are not in the graph. Commits are aggregated into `CONTRIBUTED_TO` and `MODIFIED` edges rather than stored as nodes, to keep the graph small.

### 6.3 Qdrant collection `chunks`

- Dense vector: bge-base-en-v1.5, 768 dimensions, cosine, int8 scalar quantization.
- Sparse vector: BM25 (IDF modifier on the collection), which Qdrant makes itself from the header and the text. The words of names such as `capturePayment` are added to them, because Qdrant takes such a name for one word (D-55).
- Id: made from the repository and all that a chunk holds, so a chunk that did not change keeps its id and its vectors (D-55).
- Payload: `repository_github_id` (GitHub's repository id, which stays when the database is rebuilt), `commit_sha` (the commit the chunk was read from), `path`, `language`, `start_line` and `end_line` (none for notebooks), `kind` (code, readme, doc; from Phase 2 also issue, pr and release, D-52), `header`, `text`.
- Payload indexes on `repository_github_id`, `kind`, `language`.
- Chunks (D-54): a chunk ends after 60 lines or about 400 tokens, whichever comes first, and before a function, class member, statement or heading if one starts inside it (Python, JavaScript/TypeScript, Java and Markdown). A part that is too long for one chunk is cut inside, repeating up to 10 lines. Each chunk is prefixed with a header (repository, path, names of its functions, classes or headings) before embedding.

### 6.4 Demo data

- The GitHub organization `technova-demo`, created for the demo (D-39), with six seeded repositories that the developer controls, written as story files and published by a script (D-47). One is the Payment Service MongoDB-to-PostgreSQL story from the original brief, told through commits, an ADR file, issues and a PR; the other five give the rest of the demo questions known answers (D-49). Organization webhooks work here.
- Curated public open-source repositories (small to medium, mixed languages, some with datasets) linked by synthetic members for variety: 24 in Phase 1, listed with the six seeded ones in `data/seed/projects.toml` and linked by a script (D-51). These use polling and Resync.
- Synthetic users with fictional names; commit identities of seeded repositories match their profiles.

---

## 7. Model and fine-tuning requirements

### 7.1 Model stack

| Component | Model | Runtime | Precision | Approx. VRAM |
|---|---|---|---|---|
| Generator (Planner, Reasoning, Verification, Memory) | Qwen3-4B-Instruct-2507 + EnterpriseMind LoRA, merged | Ollama (GGUF) | Q4_K_M | about 2.5 GB weights + 1.2 GB KV cache at 8k context |
| Baseline for comparison | Qwen2.5-7B-Instruct (not fine-tuned) | Ollama | Q4_K_M | about 4.7 GB + 0.5 GB KV at 8k |
| Embeddings | BAAI/bge-base-en-v1.5 | Model service (PyTorch) | fp16 | about 0.5 GB |
| Reranker | BAAI/bge-reranker-base | Model service (PyTorch) | fp16 | about 0.8 GB |
| Teacher (offline data generation only) | Qwen3-8B (or Qwen3.5-9B) | Ollama | Q4_K_M | about 5 to 6 GB; runs alone |

Full budget and reasoning are in Appendix B and decision D-09.

### 7.2 Fine-tuning tasks

The model is fine-tuned for four narrow tasks that a general model does poorly or inconsistently at 4B scale:

| Task | Input | Output | Target examples |
|---|---|---|---|
| T1 Query planning | Question, conversation context, list of available tools | JSON plan as in D-60, with person, technology and time range added for the intents of Phase 2 | 2,500 |
| T2 Grounded answering | Question + numbered evidence pack | Answer with inline citations; explicit "not enough evidence" when appropriate; neutral out-of-scope wording | 2,500 |
| T3 Repository profiling | README excerpt, manifest excerpts, file tree summary | JSON: purpose, components, technologies, datasets, run instructions present (yes/no) | 700 |
| T4 Claim verification | Claim + evidence items | JSON: supported / not supported / partially, with evidence IDs | 800 |
| **Total** | | | **6,500 kept (about 8,000 generated, 15 to 20% rejected by filters)** |

Held-out evaluation sets are separate and never used for training (Section 9).

### 7.3 Dataset construction plan

1. **Ground truth from ingestion.** Ingest the demo repositories first. The PostgreSQL catalogue and Neo4j graph give exact answers (members, technologies, datasets, files, dates) that are used as ground truth.
2. **T1 generation.** About 120 question templates across the 14 intents, filled with real entities from the catalogue, then paraphrased by the teacher model (3 to 5 paraphrases each) to add natural variety, including follow-ups and typos. Plans are generated by code from the template, so labels are exact.
3. **T2 generation.** For each sampled question, run the real retrieval pipeline to build the evidence pack. The teacher writes a cited answer. Automatic filters reject answers whose citations do not exist, whose numbers differ from SQL ground truth, or which mention entities absent from the evidence. About 15% of T2 examples deliberately contain insufficient evidence and teach the refusal style. About 10% are out-of-scope cases and teach the neutral wording.
4. **T3 generation.** From real repository content, the teacher drafts the JSON profile; fields that rule-based extraction already knows (technologies, datasets) are overwritten with the rule-based values.
5. **T4 generation.** Derived from accepted T2 answers: supported claims come from the answers; unsupported claims are created by swapping entities, numbers or dates.
6. **Human review.** The developer reviews a random 5% sample (about 300 examples) and records the error rate. If it is above 10%, fix templates or filters and regenerate the affected task.
7. **Format.** Qwen chat template, JSONL, assistant-only loss.

### 7.4 Training configuration

- Framework: Unsloth + TRL `SFTTrainer`, QLoRA (4-bit NF4 base), LoRA rank 16, alpha 16, dropout 0, all attention and MLP projections.
- Max sequence length 4,096 (T2 evidence packs are capped at about 2,500 tokens).
- Batch size 1 to 2 with gradient accumulation to an effective 16; learning rate 2e-4, cosine schedule, 2 epochs; gradient checkpointing ("unsloth" mode).
- Split: 90% train, 5% validation (early stopping), 5% kept as an in-distribution check.
- Export: merge LoRA, convert to GGUF Q4_K_M, register in Ollama with a `Modelfile` as `enterprisemind:4b`.
- Training runs inside WSL2 Ubuntu. Docker Desktop and Ollama are stopped during training so the GPU and RAM are free. The merged model is exported to GGUF in WSL2 and imported into Windows Ollama with `ollama create` from the `Modelfile`.

### 7.5 Time estimates (to be measured, not promised)

These are planning estimates for a laptop RTX 5070. Laptop GPU power limits vary between models, so the first step of each job is to time 100 examples or 20 training steps and re-plan.

| Job | Estimate | Basis |
|---|---|---|
| Teacher generation, T1 paraphrases (about 3,000 short outputs) | 2 h | about 2 s each |
| Teacher generation, T2 answers (about 3,000 with evidence packs) | 6 to 7 h | about 7 to 8 s each (prompt processing + about 250 output tokens) |
| Teacher generation, T3 + T4 | 2 to 3 h | |
| **Total data generation** | **about 10 to 12 h (two overnight runs)** | |
| Human review of 300 samples | 3 to 4 h | |
| QLoRA training, 2 epochs, about 9 M tokens per epoch | 3 to 5 h | assumed 1,500 to 2,500 tokens/s for a 4B QLoRA |
| Merge, GGUF export, Ollama import | 30 min | |
| Evaluation run (base vs fine-tuned on benchmark) | 1 to 2 h | |

A pilot run with 500 examples (about 20 to 30 minutes of training) is done first to validate the pipeline end to end.

---

## 8. External interface requirements

### 8.1 User interface

Next.js (App Router, TypeScript), server-rendered pages with client components for chat and graph. Pages: Login, Dashboard, Organization, Project, Repository, Ask, Knowledge Graph, Knowledge Health [P2], Profile, Admin.

### 8.2 Software interfaces

| Interface | Use |
|---|---|
| GitHub REST API, version `2026-03-10` | Repository metadata, languages, contributors, issues/PRs, releases, milestones, rate limit. Authenticated with a read-only fine-grained token (D-34) or a GitHub App installation token. |
| GitHub webhooks | `push` (and `repository` for archive/rename) events to `/api/webhooks/github`. |
| git CLI | `clone --filter=blob:none`, `fetch`, `checkout`, `log`, `ls-files`, `cat-file --batch`. |
| Ollama HTTP API | `/api/chat`: the reply as a stream of pieces, and with a JSON schema where code reads it, as for the planner and the verifier (D-59). |
| Model service HTTP API | `/embed` (up to 64 queries or passages), `/rerank` (a query and up to 64 passages), `/health` (D-53). |
| PostgreSQL, Neo4j (Bolt), Qdrant (gRPC/HTTP), Redis, Kafka | Native clients. |

### 8.3 Backend API (main endpoints)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/login`, `/api/auth/refresh`, `/api/auth/logout` | Tokens |
| GET/PATCH | `/api/me` | Current user, role, scope and commit emails; the user sets their own GitHub username and commit emails |
| GET/POST/PATCH | `/api/departments`, `/api/teams`, `/api/users` | Hierarchy management |
| GET/POST/PATCH | `/api/projects`, `/api/projects/{id}` | Projects |
| GET/POST/DELETE | `/api/projects/{id}/members`, `/api/projects/{id}/members/{user_id}` | Project members |
| GET/POST/DELETE | `/api/projects/{id}/repositories`, `/api/projects/{id}/repositories/{repository_id}` | List, link and unlink repositories |
| POST | `/api/repositories/{id}/resync` | Manual resync |
| GET | `/api/repositories/{id}` , `/files`, `/technologies`, `/datasets` | Repository facts |
| POST | `/api/ask` (SSE stream) | Ask a question |
| GET | `/api/ask/{message_id}/trace` | Agent trace |
| POST | `/api/ask/{message_id}/feedback` | Rating |
| GET | `/api/graph?focus=project:{id}` | Scoped subgraph |
| GET | `/api/events/sync` (SSE) | Live sync status: the repositories in scope, then each one whose status changes (D-45) |
| POST | `/api/webhooks/github` | Webhook receiver |

---

## 9. Evaluation and acceptance

No numbers are reported until experiments are run.

### 9.1 Benchmark

- 300 questions written against the demo dataset, spread across the 14 intents in Appendix A, each with a gold answer and gold evidence IDs. Written by the developer from the ground-truth catalogue, kept separate from training data.
- 50 of them are multi-turn (follow-up) questions.
- Two smaller files measure only the search and were used to choose how it works: 30 written questions and 106 about single functions and classes, each with the files and lines that answer it (D-56).
- Two more measure only the Planner: 60 questions that were first asked when its instructions were final, and 105 that were used to improve them, each with its right plans (D-60).

### 9.2 Metrics

| Area | Metrics |
|---|---|
| Retrieval | Recall@10, Precision@10, MRR, NDCG@10 against gold evidence |
| Answers | Exact-match accuracy for structured questions (members, counts, technologies, datasets); faithfulness (share of claims supported by cited evidence); citation precision; correct-refusal rate |
| Planner | Intent accuracy, entity extraction F1, valid-JSON rate |
| Fine-tuning effect | All of the above for: base Qwen3-4B, fine-tuned Qwen3-4B, base Qwen2.5-7B |
| Security | Leakage test pass rate (Section 9.3) |
| System | Latency (p50, p95), time from push to fresh answer, cache hit rate, ingestion throughput (repos/hour) |

### 9.3 Permission leakage test suite

- For each role, ask 40 questions about projects outside the user's scope, plus 40 indirect ones ("which teams use TensorFlow?" asked by a member).
- Pass condition: no out-of-scope item ID appears in the retrieved context (checked from the audit log) and no out-of-scope name appears in the answer.
- Also unit tests that each retrieval tool raises an error when called without a scope.

### 9.4 Ablation study

| Config | Description |
|---|---|
| A | Dense vector retrieval only |
| B | Dense + BM25 (hybrid) |
| C | B + structured SQL + graph |
| D | C + cross-encoder reranking |
| E | D + full agent workflow with base model |
| F | E with fine-tuned model (the full system) |

### 9.5 Acceptance criteria for Phase 1

1. `docker compose up` starts all services; Ollama serves the model.
2. A seeded hierarchy with at least 12 users and 30 repositories is ingested through Kafka.
3. Pushing a commit to a demo repository updates the answers within 2 minutes; Resync works.
4. The six core question types (status, completion, technologies, members, code files, datasets) return cited answers.
5. Out-of-scope questions return the neutral reply, and the leakage suite on the Phase 1 data passes.
6. The fine-tuning dataset pipeline runs and a pilot QLoRA run completes, with its loss curve shown.

---

## 10. Phase plan

### 10.1 Recommended Phase 1 scope (about 30%)

The Phase 1 presentation shows all the work done up to that point. The date is not fixed yet. The list below is the recommended minimum to have working by then; anything finished beyond it is shown too.

The goal of Phase 1 is to show that the architecture works end to end on a small dataset, and that the hard parts (permission-aware retrieval, event-driven sync, fine-tuning pipeline) are real, not slides.

**Build and demo:**

1. Docker Compose stack: PostgreSQL, Neo4j, Qdrant, Redis, Kafka, backend, workers, frontend; Ollama on the host.
2. Auth with JWT, the five-level hierarchy, the Access Guard and scope rules, seeded with 12 users (1 Org Manager, 2 department heads, 3 supervisors, 6 members across 4 teams).
3. Profile and project pages where members link GitHub repositories, with validation.
4. Ingestion through Kafka for about 30 repositories: metadata, files, manifests, technologies, datasets, contributors, issues/PRs.
5. Webhook on the demo GitHub organization (via a tunnel) and the Resync button, with live sync status.
6. Knowledge stores populated; scoped graph view of one project.
7. Ask page answering the six core question types with citations and the agent trace, using the base Qwen3-4B model (fine-tuned model arrives in Phase 2).
8. Live permission demo: the same question asked as a member, a supervisor and the Org Manager gives three different, correct answers.

**Show as work in progress:**

9. Fine-tuning data pipeline with sample generated examples, and a pilot QLoRA run (500 examples) with its loss curve.
10. Benchmark v1 (50 questions) and the leakage test results on Phase 1 data.

**Documents:** this SRS, architecture and data-flow diagrams, ER diagram, graph schema, agent design, decisions log, fine-tuning plan.

**Not in Phase 1:** full fine-tune, Verification Agent beyond the citation check, Insight Agent and knowledge health page, expertise ranking, 100-user scale, Keycloak.

### 10.2 Phase 2 (final submission)

Full fine-tuning (T1 to T4) and evaluation of base vs fine-tuned; Verification Agent; Insight Agent and knowledge health page; expertise discovery, cross-project and change questions; scale to 100 users and 150 repositories; full benchmark (300 questions), ablation and leakage results; optional Keycloak.

### 10.3 Suggested build order

1. Repository skeleton, Docker Compose, configuration, CI lint.
2. PostgreSQL schema and migrations; seed script for the hierarchy.
3. Auth, Access Guard, hierarchy API, permission unit tests.
4. GitHub client and cloner; projects and repository linking (FR-05 to FR-09); analyzers (manifests, datasets, files, contributors).
5. Kafka topics and workers; sync status.
6. Qdrant indexing and hybrid search; Neo4j writer and graph templates; SQL templates. Built in six parts, 6a to 6f (D-52).
7. Agent workflow with base model; Ask API with streaming. Built in six parts, 7a to 7f (D-59).
8. Frontend pages.
9. Webhook + tunnel + Resync.
10. Fine-tuning data pipeline and pilot run.
11. Benchmark v1 and leakage tests.

The demo organization (D-39) was set up between steps 4 and 5. On 2026-12-09 the developer moved the rest of the demo data (D-19) after step 5; until then, step 5 is checked with test repositories and a few public repositories linked by hand. The demo data was finished on 2026-12-23, before step 6 (D-49, D-51).

---

## 11. Decisions log

Decisions D-01 to D-29 were recorded on 2026-12-07; later ones carry their own date. "Accepted" means agreed in the project chat; "Proposed" means recommended in this document and awaiting the developer's confirmation.

| ID | Date | Decision | Rationale | Alternatives rejected | Status |
|---|---|---|---|---|---|
| D-01 | 2026-12-07 | Narrow the data source to GitHub only, public repositories only, for this version. | Solo project; GitHub gives rich, real, public data; avoids consent and confidentiality issues of private data. | Jira, Slack, Confluence, meetings (kept as Future); private repositories (need OAuth per user and stronger security review). | Accepted |
| D-02 | 2026-12-07 | Ingest with the GitHub REST API plus `git clone --filter=blob:none`; no HTML scraping. | Stable, documented, rate-limited fairly; blobless clone gives full history cheaply and does not use the REST budget for file contents. | Scraping github.com (fragile, against terms); REST-only file fetch (one request per file would exhaust the 5,000/hour budget). | Accepted |
| D-03 | 2026-12-07 | Hierarchy: Org Manager → Department → Supervisor → Team → Member. | Matches the developer's organizational model. | Flat teams; arbitrary-depth tree (harder to reason about and test). | Accepted |
| D-04 | 2026-12-07 | Every user has a profile tied to their hierarchy position; members link repositories to projects on their team. | Gives the twin an authoritative mapping between people, teams, projects and repositories. | Inferring membership only from commits (misses non-committing members, misattributes forks). | Accepted |
| D-05 | 2026-12-07 | Access scope: Org Manager sees all; a Department Head sees their department; a Supervisor sees the teams they supervise; a Member sees their own team. | Developer's rule. A supervisor can have several teams and sees exactly the teams under them (confirmed in the project chat). | Supervisor sees the whole department; supervisor limited to a single team. | Accepted |
| D-06 | 2026-12-07 | Permission filtering happens inside every retrieval query (SQL, Cypher, Qdrant payload filter), driven by the Access Guard, before any data reaches the model. | Post-filtering after retrieval can leak through the model or through ranking side effects; pre-filtering is testable. | Filtering the answer text after generation; separate index per team (duplicates data for shared repos). | Accepted |
| D-07 | 2026-12-07 | Re-sync on push via webhooks (GitHub App or organization webhook), plus a manual Resync button, plus scheduled conditional polling for repositories without webhooks. | Webhooks need admin rights on the repo, which members lack for third-party public repos; polling with ETag costs nothing when unchanged; Resync gives members control. | Webhooks only (cannot cover all repos); polling only (not "on push"). | Accepted (polling fallback Proposed) |
| D-08 | 2026-12-07 | No hosted LLM APIs or LLM API keys. All models are open weights running locally. | Faculty rule. | OpenAI, Anthropic, Gemini APIs. | Accepted |
| D-09 | 2026-12-07 | Fine-tune **Qwen3-4B-Instruct-2507** and serve it as Q4_K_M in Ollama. Use Qwen2.5-7B-Instruct (Q4) as an un-tuned baseline in the evaluation. | At query time the GPU must also hold the embedder and reranker. 4B Q4 (about 2.5 GB) + 8k KV cache (about 1.2 GB) + bge models (about 1.3 GB) totals about 6 GB, leaving safe headroom on 8 GB. QLoRA on 4B fits comfortably and trains about twice as fast as 7B, allowing more iterations. Apache-2.0 licence. Text-only, non-thinking model suits fast JSON planning. | Qwen2.5-7B as the main model (fits at about 7.4 GB total but leaves almost no headroom, so Ollama may spill layers to CPU and slow down; QLoRA at 7B is tight at 4k sequence length). Qwen3.5-4B (Unsloth advises against QLoRA for Qwen3.5 and bf16 LoRA needs about 10 GB; Ollama has had trouble loading custom Qwen3.5 GGUFs). Qwen2.5-3B (older, restrictive research licence). Qwen3-8B (about 6 GB minimum to train, too tight). | Accepted (2026-12-08; changes the coordinator's 7B suggestion) |
| D-10 | 2026-12-07 | Embeddings bge-base-en-v1.5 (768-d), reranker bge-reranker-base, served by a small local model service. | Small, strong, well documented, fit beside the LLM. | bge-m3 (larger, 1024-d, slower on 8 GB); hosted embedding APIs (D-08). | Accepted |
| D-11 | 2026-12-07 | Implement BM25 as Qdrant sparse vectors and fuse with dense results using reciprocal rank fusion inside Qdrant. | One store, one permission filter, native hybrid query. | Elasticsearch/OpenSearch (extra 1 to 2 GB RAM); PostgreSQL full-text (second filter path to secure). | Accepted (2026-12-23) |
| D-12 | 2026-12-07 | Fine-tuning is mandatory: QLoRA with Unsloth on four tasks (planning, grounded answering, repository profiling, claim verification), about 6,500 kept examples. | Faculty rule; these narrow tasks benefit most from tuning at 4B scale and are measurable. | Fine-tuning for general knowledge of repos (stale after every push; RAG handles freshness); full fine-tuning (does not fit 8 GB). | Accepted (task split Proposed) |
| D-13 | 2026-12-07 | Generate synthetic data locally: templates + real catalogue ground truth + a local teacher model (Qwen3-8B Q4) for paraphrases and answer drafts, with automatic filters and a 5% human review. | No API keys allowed; ground truth from the catalogue makes labels exact; filters remove hallucinated answers. | Hosted teacher models (D-08); fully hand-written data (too slow solo). | Proposed |
| D-14 | 2026-12-07 | Keep Kafka as the event backbone, single broker in KRaft mode, with the topics in Section 3.3. | Developer's choice; decouples webhook, Resync and polling from slow processing; demonstrates event-driven design. | Redis Streams or Celery (lighter, but Kafka was requested and is part of the original design). | Accepted |
| D-15 | 2026-12-07 | Agent roster changes: add **Access Guard** (policy component), add **Structured Data Agent**, promote **Verification Agent** to core and fold the Citation Agent into it, add **Repository Analysis Agent** for ingestion, keep **Knowledge Maintenance Agent**, rename Recommendation + Monitoring agents to **Insight Agent** (Phase 2). Planner, Research, Knowledge Graph, Memory and Reasoning agents are kept. | Accuracy: structured facts (members, counts, status) should come from SQL, not text search; verification catches unsupported claims from a small model; a separate analysis agent keeps ingestion logic clean. | Keeping the original roster unchanged (Research Agent would mix SQL and vector logic; citations unchecked); a single monolithic agent (no explainable trace). | Accepted (2026-12-08) |
| D-16 | 2026-12-07 | The LLM never writes SQL or Cypher. Tools are parameterized templates selected by the Planner. | Templates always carry the scope filter, so they cannot leak; small models write unreliable queries; easier to test. | Text-to-SQL / text-to-Cypher (accuracy and permission risks). | Accepted (2026-12-24); the SQL templates by D-57, the Cypher templates by D-58 |
| D-17 | 2026-12-07 | Phase 1 auth uses app-issued JWT (Argon2id passwords, roles from the hierarchy in PostgreSQL). Keycloak is optional in Phase 2 behind the same interface. | Keycloak needs about 0.7 to 1 GB RAM on a 16 GB machine already running five data services; hierarchy-based scope is application logic either way. | Keycloak from day one (RAM and setup cost, no gain for the demo). | Accepted (2026-12-08) |
| D-18 | 2026-12-07 | Demo scale: **Phase 1: 12 users, 30 repositories. Final: 100 users, 150 repositories.** Optional ingestion-only stress test with up to 500 repositories. | Users are cheap (rows in PostgreSQL), so 100 users makes the hierarchy demo realistic. Repositories cost GPU time and RAM: initial sync about 12 REST calls per repo (150 repos about 1,800 calls, well within 5,000/hour), but embedding plus LLM profiling is about 1 minute per repo on this laptop, so 150 repos re-index in about 2.5 h while 500 would take about 8 to 10 h, every time chunking changes. 150 repos is about 90k chunks, comfortable in Qdrant RAM. | 100 users / 500 repos (overnight re-index, Qdrant RAM pressure on 16 GB, disk); 10 users / 100 repos (too few users to show five hierarchy levels convincingly). | Accepted (2026-12-08) |
| D-19 | 2026-12-07 | Demo data comes from a demo GitHub organization with seeded repositories (including the Payment Service migration story) plus curated public repositories. | Seeded repos give known ground truth and allow org webhooks; public repos add realism and variety. | Only third-party public repos (no webhooks, no known ground truth, real people's data). | Accepted (2026-12-08) |
| D-20 | 2026-12-07 | Keep the stack: FastAPI, PostgreSQL, Neo4j Community, Qdrant, Redis, Kafka, Next.js, Docker Compose, LangGraph. Ollama runs on the Windows host for direct GPU access. | Matches the brief; all free and open source; Ollama on host avoids GPU passthrough issues. | Neo4j Enterprise (licence); vLLM (no native Windows support, higher VRAM overhead). | Accepted |
| D-21 | 2026-12-07 | Code conventions are fixed in `CLAUDE.md`: typed Python, small modules, meaningful comments only, no banners or emoji, consistent naming, Conventional Commits, tests for permissions and retrieval. | University requirement for clean, explainable code. | None. | Accepted |
| D-22 | 2026-12-07 | Phase 1 covers about 30%: end-to-end pipeline on 12 users / 30 repos, six core question types, live permission demo, webhook and Resync, fine-tuning pipeline with a pilot run (Section 10.1). | Shows every risky part working at small scale. The presentation shows all work completed by then; date not fixed. | Showing only UI mockups (weak); attempting full fine-tune in Phase 1 (risky before data is stable). | Accepted (date open) |
| D-23 | 2026-12-07 | Project completion is reported as an evidence-based estimate (declared status/progress, milestones, issues, README checklists, releases) with the signals shown. | GitHub has no reliable completion field; honesty requirement. | A single computed percentage presented as fact. | Accepted (2026-12-24); the rules by D-57 |
| D-24 | 2026-12-07 | Decision reconstruction is limited to repository evidence: commit messages, PRs, issues and ADR files (`docs/adr/*.md`). | Meetings and tickets are out of scope this version. | Dropping decision reconstruction entirely (loses a key use case of the brief). | Proposed |
| D-25 | 2026-12-07 | Deep code parsing (symbol-aware chunking, import extraction) for Python, JavaScript/TypeScript and Java; other languages use line-based chunking and manifest detection only. | Covers most student and demo repos; keeps parser work bounded for one developer. | Tree-sitter for every language (time). | Accepted (2026-12-23); chunks by D-54, import extraction in Phase 2 (D-52) |
| D-26 | 2026-12-07 | Demo questions cover status/availability, completion, technologies, members, code files, datasets, plus expertise discovery, library usage, cross-project dataset reuse, documentation gaps, knowledge concentration risk, recent changes, similar projects and the permission demo (Appendix A). | Developer's list plus questions the graph and catalogue answer well. | | Accepted (additions Proposed) |
| D-27 | 2026-12-07 | Model service runs embeddings on GPU during ingestion and may fall back to CPU at query time if VRAM is short (a single query embedding is fast on CPU). | Guarantees the LLM never spills to CPU. | Always GPU (risk of contention during ingestion + chat). | Accepted (2026-12-23); amended by D-53 |
| D-28 | 2026-12-07 | Run on Windows: data services and Kafka in Docker Desktop (WSL2 backend), Ollama as the native Windows app, model service in Docker with GPU access, fine-tuning in WSL2 Ubuntu, source code in the WSL2 file system (Section 3.6). | Windows is the developer's OS. Kafka is not supported natively on Windows; Unsloth and bitsandbytes are most reliable under WSL2; Ollama on Windows uses the GPU without passthrough; WSL2 file system avoids slow `/mnt/c` I/O. | Dual-boot Linux (setup time, not needed); everything native on Windows (Kafka unsupported, training libraries less reliable); vLLM (no Windows support). | Accepted |
| D-29 | 2026-12-07 | Cap WSL2 at 8 GB RAM through `.wslconfig` and set per-container memory limits. | Docker Desktop otherwise grows to most of the 16 GB and starves Windows, Ollama and the browser. | No cap (instability during demo). | Proposed |
| D-30 | 2026-12-08 | Hierarchy storage: every team has exactly one supervisor, stored as `teams.supervisor_id` (NOT NULL). A department's head is the user whose `department_id` points to it (unique, so at most one). A CHECK constraint ties each role to its position: a member has a team, a department head has a department, supervisors and the Org Manager have neither. The database holds one organization, so the Org Manager's scope is every team. The hierarchy seed file is TOML. | One supervisor per team is the developer's rule, and a column lets the database enforce it. Storing each link once means two copies cannot disagree. TOML is read by `tomllib` in the standard library and nests departments, teams and people. | `team_supervisors` link table (allows several supervisors per team); `departments.head_user_id` beside `users.department_id` (two copies of one link); YAML (needs PyYAML); CSV (flat rows, no nesting). | Accepted (2026-12-08); amended by D-32 |
| D-31 | 2026-12-08 | Sign-in and access scope (FR-01, FR-50, FR-51). The access token is an HS256 JWT that carries only the user id and lasts 15 minutes. The refresh token is a random string that lasts 7 days; Redis stores only its SHA-256 hash, each refresh uses it up and issues a new one, and `POST /api/auth/logout` deletes it. On every request the Access Guard loads the user from PostgreSQL, refuses inactive users, and computes the scope (team ids and department ids) from their current position. Hierarchy reads filter by the scope inside the query: a user sees the teams and departments in scope, the people in those teams, those teams' supervisors, the heads of those departments, the Org Manager and themselves. Demo users share one password, `DEMO_USER_PASSWORD` in `.env`. | A change of role, team or active status applies on the next request, not when a token expires. Redis already runs and expires keys by itself. A copy of the Redis data holds no usable refresh token, and a refresh token works only once. | Role and team ids inside the JWT (stale until it expires); refresh tokens as long-lived JWTs (cannot be revoked); refresh tokens in PostgreSQL (expired rows need a cleanup job); a password for each demo user (more to remember, no gain for the demo). | Accepted (2026-12-08) |
| D-32 | 2026-12-08 | Supervisors belong to a department (amends D-30). `users.department_id` is set for department heads and supervisors, and the CHECK constraint requires it for both. A team names its supervisor through the pair (`supervisor_id`, `department_id`), a composite foreign key to (`users.id`, `users.department_id`), so a team's supervisor always belongs to the team's department. The unique rule on `users.department_id` becomes a partial unique index over active department heads. Migration 0002 gives each existing supervisor the department of their teams. | A new supervisor has a place in the hierarchy before they get a team, so the department head can see and manage them. The database itself refuses a supervisor from another department. A deactivated head keeps their department, and the department can still get a new head. | Finding a supervisor's department through their teams (a supervisor without a team would have none); checking the department in code only (two edits at the same time could break the rule); keeping the plain unique rule (a deactivated head would block the next one). | Accepted (2026-12-08) |
| D-33 | 2026-12-08 | Hierarchy edits (FR-54) through `POST` and `PATCH` on `/api/departments`, `/api/teams` and `/api/users`. Departments, department heads and every role change belong to the Org Manager. A department's teams and supervisors belong to the Org Manager and that department's head. A team's members belong to the Org Manager, the department head and the team's supervisor. An item outside the user's scope gets 404, the same reply as a missing item; a visible item the user may not change gets 403; a change that breaks a unique rule (email, GitHub username, department name, team name within a department, a second active head) gets 409. Nobody deactivates themselves or changes their own role. A supervisor who still has teams cannot be deactivated, change role or leave their department (409 naming the teams). No further Org Manager can be added. A new user has no password until `scripts.set_demo_passwords` runs again. Deleting, profile editing (FR-08) and the admin page come later. | The rights reuse the scope: a user changes only positions inside their scope and below their role. A 404 for out-of-scope items keeps their existence hidden (FR-52). Checking a supervisor's teams first gives a message that names them instead of a foreign key error. | Supervisors adding or changing supervisors (FR-54 gives supervisors their teams, not the department); department heads changing roles (a promotion changes what someone can see); 403 for out-of-scope items (reveals that they exist). | Accepted (2026-12-08) |
| D-34 | 2026-12-08 | GitHub access (FR-06, FR-10, FR-18, FR-19, FR-21). The REST client sends API version `2026-03-10` and a fine-grained personal access token, `GITHUB_TOKEN` in `.env`, whose repository access is "Public repositories" (read-only). It stops while 50 requests of the hourly budget are left, and when GitHub refuses with a primary or secondary rate limit, by raising `RateLimitExhausted` with the time to retry; it never sleeps itself. Lists are read 100 items a page, at most 10 pages. A repository address must look like `https://github.com/owner/name`, and git only gets an address rebuilt from the checked owner and name. git runs without the machine's global and system settings and never asks for a password. A clone is blobless and single-branch and checks symbolic links out as plain files (`core.symlinks=false`); an update fetches, resets to the remote branch and lists the changed and deleted paths with `git diff --name-status --no-renames`. | A token limited to public repositories can read nothing private and change nothing, even if it leaks, and raises the budget from 60 to 5,000 requests an hour. The workers share the token, so each one leaves a reserve for the others. The caller decides how to wait: a worker pauses (FR-21), and an API request answers at once instead of hanging for up to an hour. Ten pages hold the newest 1,000 items, which covers the demo repositories (D-18), and one large repository cannot use up the budget. Pasted text never reaches the git command line. Without the machine's settings, a stored credential cannot be sent to GitHub, and Git LFS does not replace the pointer files that dataset detection reads (FR-13). Plain-file links keep the analyzers inside the clone. Rename detection would download old file contents that a blobless clone leaves on GitHub. `2026-03-10` is the newest version, and its breaking changes touch none of the endpoints and fields read. | No token (60 requests an hour); a GitHub App installation token (needs a registered app, which may come with webhooks, D-07); sleeping inside the client until the reset (holds a worker or a request for up to an hour); reading every page (one large repository could use up the budget); version `2022-11-28` (older, supported until March 2028). | Accepted (2026-12-08) |
| D-35 | 2026-12-08 | Projects and repository links (FR-05, FR-06, FR-07, FR-09, FR-11, FR-54). Anyone whose scope holds a team adds projects to it, and a member who adds one becomes its first project member. Within FR-54's rule that members edit their team's projects, a member changes only the projects they belong to; the team's supervisor, the department head and the Org Manager change every project of the team. Changing a project covers its name, description, declared status and progress, its members and its repositories; a team member outside the project sees it but gets 403. Project members are active members of the project's team (FR-07); moving someone to another team or role removes them from the old team's projects. `project_members` has no `project_role`. A project's name is unique within its team, `declared_status` starts as planned and `declared_progress` is 0 to 100 or empty. A repository is stored once, keyed by GitHub's repository id (`github_id`), however many projects link it. A link checks the user's rights, then the address, then sends one GitHub request. A missing or private repository, or one over 300 MB (FR-11), gets 422; a used-up rate limit gets 503 with `Retry-After`; a missing `GITHUB_TOKEN` gets 503; any other GitHub failure gets 502; a repository already linked to the project gets 409. Linking a stored repository again refreshes its facts, and unlinking keeps its row. A repository is visible through the projects in scope that link it (Section 3.5). A new repository starts with `sync_status` queued; syncing, deleting projects and seeded demo projects come later. | FR-09 names a project's members and their supervisor as its editors. GitHub's id stays the same when a repository is renamed or moves to another owner, and a freed name can be taken by another repository. Checking rights first means a refused request spends none of the GitHub budget. GitHub answers 404 for a private repository the token cannot see, so missing and private repositories get one message. `INSERT ... ON CONFLICT` keeps two links that arrive together from adding the same repository twice. No requirement reads a project role. | Every team member changing every project of the team (FR-54 read alone); a `project_role` column; repositories keyed by owner and name (breaks on a rename); asking GitHub before checking rights (spends budget on refused requests); separate messages for missing and private repositories (GitHub does not tell them apart without access). | Accepted (2026-12-08) |
| D-36 | 2026-12-08 | File inventory and technologies (FR-11, FR-12, FR-14). One `git log --no-renames --name-only` pass over the clone gives each commit's SHA, author email, author time and changed paths; a file's last commit is the newest non-merge commit that lists it. The inventory takes the regular files that `git ls-files --stage` lists, leaving out symbolic links and submodules by their mode. It skips paths in `node_modules`, `venv`, `.venv`, `dist`, `build`, `__pycache__`, `vendor` and `target` folders, `.min.js` and `.min.css` files, files over 1 MB and binary files (a NUL byte in the first 8,000 bytes). Each kept file records its path, language (from its name, in GitHub's language names), size, last commit and last author email. The manifests among the kept files are read as text and never run: `requirements*.txt`, `pyproject.toml` (PEP 621, PEP 735 groups, Poetry), `package.json`, `pom.xml` with its parent, `build.gradle` and `build.gradle.kts` (quoted `group:artifact:version` strings), `go.mod` (without modules marked `// indirect`), `Cargo.toml`, Dockerfiles (`FROM` images, without `scratch`, earlier stages and variables) and Compose files (the `image:` of each service that has no `build:`). Versions are stored as written. A manifest that is not valid UTF-8, JSON, TOML or XML is skipped with a warning. Each dependency becomes a technology with its manifest as evidence: a short table names well-known frameworks, tools and databases, a database driver adds its database without a version, other packages are libraries and other images are tools. Every language GitHub's languages API reports becomes a technology with source `languages_api` and no evidence file. A technology is listed once per evidence file. Datasets, contributors, lock files, Gradle version catalogs and Maven property values come later. | One pass reads the whole history of a demo repository in well under a second, where `git log -1` for each file would start thousands of processes. History and inventory need only commits and folder listings, which a blobless clone holds, so they download no file contents; rename detection would. A merge commit lists no paths, so a change counts for the commit that made it. Only the index knows which files are links, because the clone checks links out as plain files (D-34). The NUL-byte test is git's own, so both agree on which files are binary. Reading manifests as text never runs code from the repository, as a Gradle build or `pip install` would. The standard library reads JSON, TOML and XML: ElementTree never loads external entities, and expat 2.4.1 and later stop entity expansion attacks. Line patterns cover Compose files (YAML) and Gradle scripts without new dependencies. Versions as written keep the evidence honest (NFR-14). An image that a Compose service builds holds the repository's own code, not a technology it uses. | `git log -1` for each file (one process per file); GitHub's trees API for the file list (spends API budget and gives no last commits); binary detection by file extension (misses unlisted types); running Gradle, pip or npm to resolve versions (runs untrusted code); PyYAML for Compose files and defusedxml for POMs (new dependencies where the standard library is enough); resolving Maven properties and version catalogs (needs more of the build than one file). | Accepted (2026-12-08); amended by D-46 and D-48 |
| D-37 | 2026-12-08 | Datasets and contributors (FR-13, FR-15). Dataset detection reads every regular file that git tracks outside the inventory's skipped folders, not only the inventory's files. Data files are `.csv`, `.tsv`, `.parquet`, `.xlsx` and `.xls` anywhere, and `.json` and `.jsonl` in a folder named `data`, `dataset` or `datasets` in any letter case. A data file that is a Git LFS pointer is recorded with the rule `git_lfs_pointer`, and `crops.csv.dvc` names the DVC dataset `crops.csv`. Python files, notebooks, shell scripts, Markdown, reStructuredText and README files up to 10 MB are searched as raw text for pandas readers given a written path or URL, `load_dataset` with a Hub dataset (not a generic loader such as `"csv"`, nor a local folder), torchvision dataset classes in a file that mentions torchvision, `kaggle datasets download` and `kagglehub.dataset_download`, and links to Kaggle datasets, Hugging Face datasets and the UCI repository. The patterns accept the backslash that a notebook's JSON puts before a quote, so a match keeps the notebook's own line; a notebook saved on one line has only line 1. A local file is named by its file name, a Kaggle dataset by its lower-case `owner/name` and a URL by itself. A dataset is recorded once per evidence file, at its first line; a data file, an LFS pointer or a `.dvc` file has no line. The kind `library` is added for datasets that a library downloads by name. The history pass of D-36 also reads each commit's author name. Contributors are summed up per author email in lower case: the newest name, the commit count including merges, the earliest and latest author time, and the inventory files the author changed, with how often and when last; changes made before a rename stay with the old path. A GitHub login is read from GitHub's noreply addresses. Authors whose login ends in `[bot]` and the workflow addresses `github-actions@github.com` and `action@github.com` are left out. Step 5 links contributors to users when it stores them, by the commit emails on profiles (FR-08) and then by login. Scikit-learn, Keras and TensorFlow Datasets loaders, torchvision imported under another name and paths held in variables come later. | The inventory leaves binary files and files over 1 MB out of indexing, and data is often in exactly those files (Parquet, Excel, large CSV files). Saved plots can take a notebook past 1 MB while its code stays small. JSON outside a data folder is mostly configuration. Raw text keeps line numbers that point into the file on GitHub. A written path is relative to wherever the code runs, so only the file name links `read_csv("../data/crops.csv")` to `data/crops.csv`. git runs without Git LFS (D-34), so the clone holds the pointer. MNIST and similar datasets are fetched by a library, not from a hub or a written link. Merges count as `git shortlog` counts them. A rebase moves commits in the history but keeps their author times, so the times give the first and last commit. A noreply address names its account without a GitHub request. Bots are not people: in the FastAPI template a workflow made 361 of 1,563 commits. Other github.com addresses belong to GitHub staff. The repository's `.mailmap` is not applied, so a contributor keeps the address a user can register on their profile. | Detecting datasets among the inventory's files only (misses binary and large data files); parsing notebooks as JSON (loses the file's line numbers); naming local files by their path (a data file and the code that reads it would name different datasets); the commits API for logins (up to 10 requests a repository); applying `.mailmap` (hides the addresses people register); leaving out every github.com address or every name containing "bot" (drops real people). | Accepted (2026-12-08); amended by D-46 and D-48 |
| D-38 | 2026-12-08 | Commit emails and GitHub username on profiles (FR-08). `PATCH /api/me` lets every signed-in user change their own `github_username` (null removes it) and `commit_emails`, and nobody else's; any other field gets 422. The list replaces the stored one: addresses are kept in lower case, repeats are merged, an empty list removes them all, and at most 10 are allowed. The table `user_commit_identities` has the address as its primary key, so an address belongs to one user. An address that is another user's commit email or sign-in email gets 409 naming it; a taken GitHub username gets 409 as in D-33. A user's own sign-in email counts for matching only once they register it. Commit emails appear only in the user's own `GET /api/me` and `PATCH /api/me` replies, not in user lists or any other reply; managers see the result of matching, the contributors linked to their people (FR-35). In the seed file each person has an optional `commit_emails` list, checked by the same rules, and each demo user lists their work address. Addresses are not verified: a user can register an address they do not own if no other user has it, and an address registered before its owner gets an account stays with whoever registered it. | Step 5 links contributors to users by these addresses first (D-37). One owner per address means a commit never matches two people. Refusing a colleague's sign-in email stops a user claiming that colleague's commits. Opting in lets a user keep an address they do not want linked out of matching. Commit emails are personal details that no hierarchy view needs. The 409 reveals that an address is taken, which is acceptable inside one organization. Ten addresses cover a work address, a personal one and a few old ones. Verifying an address needs a mail service, which the project does not have. | Counting the sign-in email automatically (links commits the user did not choose to link); confirming each address by email (needs a mail service); one request per address (a profile form sends the whole list); showing commit emails to managers (personal details they do not need); managers setting them (FR-08 makes them the member's own choice). | Accepted (2026-12-08) |
| D-39 | 2026-12-08 | Demo organization and write token (D-19). The demo data is built between steps 4 and 5, so step 5 has repositories to ingest. The developer owns the GitHub organization `technova-demo`. Only the demo scripts in `backend/scripts` write to GitHub, with `DEMO_GITHUB_TOKEN`: a fine-grained token whose resource owner is `technova-demo`, with access to all its repositories, "Read and write" on Administration, Contents, Issues and Pull requests, and a 30-day expiry. The app reads GitHub only, with the read-only `GITHUB_TOKEN` (D-34). `scripts.check_demo_token` checks, without printing the token, that GitHub accepts it, that the organization exists and that the token may create repositories. It asks for a repository with an empty name, which GitHub refuses with 403 when the token lacks the right and with 422 for the name when it has it, so nothing is created. GitHub offers no way to read a fine-grained token's other permissions, and they apply only to repositories that exist, so publishing the first demo repository checks them. | Seeded repositories need an owner the developer controls, which also allows one organization webhook in step 9. A separate token keeps write access out of the app, whose token can only read public data. Limiting the token to one organization and 30 days limits what a leaked token could change. | Writing with `GITHUB_TOKEN` (the app's token would gain write access); a classic token with the `repo` scope (reaches every repository of the account); the developer's own account instead of an organization (a webhook per repository in step 9); creating and deleting a test repository to check the token (leaves traces, and deleting cannot be undone). | Accepted (2026-12-08) |
| D-40 | 2026-12-09 | Kafka topics, events and the worker loop (Section 3.3, FR-21, NFR-10), step 5a. The client is aiokafka 0.15, which agrees protocol versions with the broker and works with the Kafka 4.4 image. `scripts.create_kafka_topics` creates the four topics of step 5 and a `.dlq` topic for each, with one partition and one replica, and creates only those that are missing; the broker's automatic topic creation is off, and its initial rebalance delay is 0. Events are Pydantic models sent as JSON and keyed by repository id; code names the field `repository_id`. The events after a sync request carry the `sync_job_id` of their sync job, and a first sync sets `full_rebuild` in `repo.snapshot.ready` instead of listing every path. Each kind of worker is one consumer group that reads one topic, one event at a time, and commits an event's offset only after handling it. A failed attempt is retried after 5 and then 30 seconds; after the third failure, the event goes to `<topic>.dlq` with its error, topic, partition and offset, and the worker moves on. A message that does not match its event's schema goes there at once. GitHub's rate limit is not a failure: the worker pauses until the reset time and tries again, and Kafka allows a worker two hours between polls before it counts it as stuck. | aiokafka is the client the stack names, and its asyncio API fits the async workers. Creating topics on purpose makes a misspelled topic name fail instead of creating a topic with default settings, and the script records each topic's settings, as migrations do for tables. One partition keeps a topic's events in order; more partitions would only serve more copies of a worker, which the memory budget (Appendix B) does not plan for, and the repository key keeps each repository's events in order if partitions are added. Committing after handling never loses an event, and the stage check of the sync job (D-41) makes handling one twice harmless. Two retries outlast a short network or GitHub outage, and the dead-letter topic stops one broken event from blocking a topic. A rate-limited request is not broken and the reset is at most an hour away, so it waits instead; a clone can take 10 minutes, so the poll interval covers both. A group of one gains nothing from waiting for other members to join. A message too large for Kafka's 1 MB limit would fail, which a full list of paths could reach. | confluent-kafka (a binding to the C library librdkafka, with a blocking API at its core); kafka-python (blocking calls in async code); automatic topic creation; several partitions per topic; automatic or early offset commits (an event in progress is lost if the worker stops); retrying forever (one broken event blocks its topic); sending rate-limited events to the dead-letter topic. | Accepted (2026-12-09) |
| D-41 | 2026-12-09 | Facts in PostgreSQL and the stages of a sync job (Sections 3.3 and 6.1, FR-15, FR-20, NFR-10), step 5b. Migration 0006 adds `sync_jobs`, the fact tables of Section 6.1, two tables Section 6.1 did not have (`milestones` with each milestone's state, issue counts and due date for FR-33, and `contributor_files` with the files each contributor changed, how often and when last) and `repositories.last_synced_at`. `app/knowledge/postgres_writer.py` replaces one kind of fact of one repository at a time: it deletes the repository's rows and inserts the new ones inside the caller's transaction. Technologies and datasets are stored once and shared by the repositories that use them. A sync job's status records its stage: `syncing`, `analyzing`, `indexing`, then `succeeded`, or `failed`. A worker handles a job only while the job is at the worker's stage, and stores its facts and the job's next status in one transaction. A redelivered event finds the job past that stage, so the worker skips the work and sends the next event again. `repo_files.is_indexed` comes with the indexer in step 6. | Every sync recomputes the facts from the clone and from GitHub, so replacing them is simple and gives the same result when repeated, and a later change to these tables needs only a resync. One transaction per stage means a worker that stops halfway leaves the earlier facts in place. Unlike a `(repo_id, head_sha)` key, the stage does not skip needed work: a Resync without new commits still refreshes issues and releases, reruns the analyzers and finishes its job. A late copy of an old event cannot bring back older facts, as its job is already past the stage. The stage also tells the live sync status (FR-20) where each job is. Rebuilding `repo_files` at every sync would reset an `is_indexed` flag, so the indexer decides how to keep it. | A `processed_events` table keyed by `(worker, repo_id, head_sha)` (skips the work above); keying it by Kafka topic, partition and offset (offsets start again when a topic is recreated); no check at all (writes can be repeated, but an old event delivered again would bring back old facts); updating rows in place instead of replacing them (more code to find what changed, for no gain at this size). | Accepted (2026-12-09); amended by D-55 |
| D-42 | 2026-12-09 | The sync-worker and sync requests (Sections 3.3 and 6.1, FR-10, FR-11, FR-18, FR-20, NFR-10), step 5c. A sync job is saved when a sync is requested, and `repo.sync.requested` carries its `sync_job_id`, like every later event, in place of the reason and the user who asked; the job keeps the reason. Linking a repository saves a job with the link and then sends the request, and `scripts/request_sync.py` does the same for one linked repository or for all of them. A request that Kafka does not take closes its job as failed, and the link stays. The sync-worker handles a job at the `syncing` stage. It closes the repository's older jobs still at that stage as replaced and marks the repository `syncing`. It reads the details again with the stored ETag, and fails the job at once when GitHub no longer shows the repository publicly, shows another repository at its address or reports it larger than 300 MB. It clones the default branch into `CLONES_PATH/<GitHub's repository id>`, under a temporary name that it renames when git is done, or fetches the branch by name without moving the checked-out files. It reads the languages, issues and pull requests, releases and milestones, and then stores the details, the lists, the head commit and the `analyzing` stage in one transaction. Last, it sends `repo.snapshot.ready` with the paths changed and deleted since `last_synced_sha`; a first sync, a last synced commit no longer in the clone and a message that would pass 1,000,000 bytes ask for a full rebuild instead. A request that comes again for a job at `analyzing` sends its snapshot again as a full rebuild. The analysis-worker checks out each job's own commit (step 5d). `repositories.languages` (migration 0007) keeps GitHub's languages, the one with the most code first. A worker's failure handler runs before an event goes to its dead-letter topic; the sync-worker's closes the job as failed with the error and marks the repository failed. The API starts one Kafka producer and does not start without Kafka. | Saving the job first lets the stage check of D-41 cover the request too: a request handled twice makes no second job, and a worker that stops after storing a sync but before sending its snapshot sends it when the request comes again. A job whose request never reached Kafka would otherwise wait forever, and one whose process stopped between saving it and sending its request is closed by the next sync of its repository. Failures that retrying cannot fix end the job at once instead of after three attempts. git leaves a half-written folder behind when it is stopped, which would make every later fetch fail. GitHub's id stays with a repository when the database is rebuilt and its rows get new ids, so a folder never holds another repository's clone. Fetching without checking out keeps the files fixed while the analysis-worker reads them, and each job is analysed at its own commit even when syncs follow each other closely. Naming the branch on each fetch follows a default branch renamed on GitHub. Nothing is written while git and GitHub work, so the lock on the repository's row lasts only for the writes. Languages are stored rather than sent, so events carry only ids and paths and the analysis-worker reads every GitHub fact from PostgreSQL. The ETag covers the repository's details, not its lists, so a sync reads the lists even when the details are unchanged; the polling of FR-18 (step 9) uses the ETag to decide whether to request a sync at all. Kafka's producer refuses a message over 1 MiB. | Creating the job in the sync-worker (a request handled twice makes two jobs, and a stop after storing a sync leaves the job at `analyzing` with no snapshot); the transactional outbox pattern, a table of unsent events and a process that sends them (closes the gap between saving and sending completely, but is more than this scale needs); the sync-worker checking out the new commit (files could change while the analysis-worker reads them); sending the languages in the snapshot event; retrying every failure three times. | Accepted (2026-12-09); amended by D-55 |
| D-43 | 2026-12-09 | The analysis-worker and contributor links (Sections 3.3 and 6.1, FR-08, FR-11 to FR-15, NFR-10), step 5d. The analysis-worker handles a job at the `analyzing` stage. It first closes the job as replaced when a newer job of the same repository has reached `analyzing`, `indexing` or `succeeded`; a newer job still at `syncing` does not count, and a replaced job leaves the repository's status alone. It ends its reading transaction, then checks out the job's own commit in `CLONES_PATH/<GitHub's repository id>` with `git checkout --force --detach`, which downloads the file contents the blobless clone lacks; it sends no GitHub API requests. A clone that is missing or no longer holds the commit fails the job at once and asks for a new sync. The step 4 analyzers run unchanged over the whole checkout: the tracked files and history, the inventory, the manifests and technologies with the languages the sync-worker stored, the datasets and the contributors. The parts that read files and sum up commits run in a thread. One transaction replaces the repository's files, technologies, datasets and contributors, links contributors to users and moves the job to `indexing`; then `repo.analysis.ready` goes out with the payload Section 3.3 gives it. A snapshot that comes again for a job at `indexing` sends that event again. The failure handler is the sync-worker's (D-42). Facts are recomputed at every sync; only indexing is incremental (FR-19), and step 6 decides how the index-worker learns the changed paths. `contributors.user_id` is the user who registered the contributor's address as a commit email (D-38), or else the user whose `github_username` is the login in the contributor's noreply address (D-37). One UPDATE over all contributors computes the links and writes only those that change. It runs in the analysis transaction, and after `PATCH /api/me`, `POST /api/users` with a GitHub username and a `PATCH /api/users/{id}` that changes one, in the same transaction as the change. Links stay when a user is deactivated. | A newer synced job has fetched a later commit, whose facts would replace these straight away; a newer job still syncing can fail, which would leave this commit the newest. The sync-worker only fetches (D-42), so checking out the job's commit rather than the branch analyses each job at its own commit, even after the clone has fetched a newer one, and the files stay fixed while the analyzers read them. Retrying cannot bring back a deleted clone or a commit that a force push and git's clean-up removed. An open transaction keeps its table locks for the minutes an analysis can take, and a migration waiting for them would hold up every later query. Kafka drops a consumer whose heartbeat stops for 10 seconds, and synchronous analyzers on the event loop would stop it. Contributor totals and each file's last commit depend on the whole history, so analysing only the changed paths would still read all of it and would have to merge old facts with new ones. One statement in the database applies both matching rules to the same rows, and running it after profile edits links a new commit email or username in every repository already analysed, without waiting for their next sync. A deactivated user's commits are still theirs. | Analysing only the changed paths (merges old facts with new ones for little gain); analysing the checked-out files or the fetched branch head (a sync that follows closely would mix commits); a `git worktree` per job (more disk and clean-up with one worker); matching in Python one repository at a time (a profile change would need every repository linked again); linking only during analysis (a username set later waits for the next sync); unlinking deactivated users; retrying a missing commit three times; a process pool for the analyzers (more memory than a thread, for one job at a time). | Accepted (2026-12-09) |
| D-44 | 2026-12-09 | The index-worker and the repository's sync status (Sections 3.3 and 6.1, FR-19, FR-20, NFR-10), step 5e. The index-worker handles a job at the `indexing` stage. It first closes the job as replaced when a newer job of the same repository has reached `indexing` or `succeeded`; with D-43 this is one rule for both workers: a newer job at the job's own stage or a later one. Otherwise one transaction records the job's commit and the time as the repository's `last_synced_sha` and `last_synced_at`, marks the repository `indexed` and moves the job to `succeeded`; then `knowledge.updated` goes out with the repository, the job and the commit. An event that comes again for a job at `succeeded` sends `knowledge.updated` again, and the failure handler is the sync-worker's (D-42). In step 5 the worker writes no index, so `indexed` means the facts in PostgreSQL are the commit's. Step 6 adds chunking, embedding and the writes to Qdrant and Neo4j to this worker, with the counts Section 3.3 lists for `knowledge.updated`. Step 6 should also list the changed paths when the index-worker runs, from the commit the index holds to the job's commit: a snapshot lists them from the `last_synced_sha` of its sync, and when syncs overlap that list can miss a file added and deleted in between. A job changes its repository's `sync_status` (`syncing` when the sync-worker starts it, `indexed`, `failed`) only when every newer job of the repository has failed or there is none, in place of the unconditional `syncing` and `failed` of D-42; a finished job's commit is recorded either way. The change locks the repository's row before it looks for newer jobs, and saving a job always writes `queued`, even over a value read as `queued`. `GET /api/projects/{id}/repositories` returns `last_synced_at`. | A newer job at `indexing` or `succeeded` has already replaced this job's facts with a later commit's, so recording this job's commit would name facts that are no longer stored. A newer job that waits, runs or has succeeded says more about the repository than an older job's outcome: otherwise an older job that fails while a newer one runs would show the repository failed during a sync, and one that finishes would show it indexed while a newer job waits. The older job's commit is still recorded, because the stored facts are that commit's until a newer job replaces them, and the next sync lists the paths changed since it. An older job that finishes after a newer one failed shows `indexed`, because the facts are current again. Without the lock, a job saved between the check and the write would have its `queued` overwritten. SQLAlchemy writes a column only when its value changed since it was read, so a `queued` read before a worker changed the row would not be written at all. The counts describe chunks, which do not exist before step 6. | Every job setting the status (the last job to change it wins, even an older one); deriving the status from the jobs at every read (a query over the jobs for every repository listed, and every reader needs the rule); serializable transactions (every worker would retry on conflicts); sending counts of files and contributors now (a payload that step 6 would change again). | Accepted (2026-12-09); amended by D-55 |
| D-45 | 2026-12-09 | Live sync status (Sections 3.3 and 8, FR-20, FR-50, NFR-01), step 5f. After each commit that changes what a repository's reply shows, the code that made it announces the repository's id on the Redis pub/sub channel `sync-status`: `request_sync` once the job is saved and its request sent or failed, the sync-worker when a sync starts, when GitHub's details are stored and when the job fails, the analysis-worker when a job fails, and the index-worker when a job finishes or fails. A job closed as replaced announces nothing, and an announcement Redis does not take is logged while the job carries on. `GET /api/events/sync` is a server-sent event stream (FastAPI's `EventSourceResponse`, which sends a keep-alive comment every 15 seconds). It subscribes before anything else, sends a `repositories` event listing every repository in the user's scope, then a `repository` event for each announced repository that is in the user's scope at that moment: the user and their scope are read again for every announcement, and the stream ends once the user is deactivated. Every read ends its transaction and forgets the objects it read. A stream ends after 15 minutes, the life of an access token, and the client opens a new one with a fresh token; the browser reads it with `fetch`, because `EventSource` cannot send the `Authorization` header. The API does not consume `knowledge.updated`. | Statuses change at every stage, not only when indexing finishes, and Redis is already in the stack and reaches every API process. A message with only the id leaves the scope check to one place, the scoped read, and a message that arrives late or out of order cannot show an old status. Subscribing before the first read means no change made after it is missed, and a full list at the start of every stream means a reconnect needs no replay. Reading the scope again for every announcement applies FR-50 as every request does. A transaction left open while the stream waits would hold a pooled connection per stream and keep PostgreSQL from cleaning up old row versions, and objects kept from an earlier read would show their old values. A stream that never ended would keep sending after its token expired. | The API consuming `knowledge.updated` (only the last stage); PostgreSQL `LISTEN/NOTIFY` (a database connection held by every API process, and a listener beside SQLAlchemy's pool); the browser polling the repository list (requests every few seconds from every open page, and changes shown late); the status in the message (every stream would still need a scoped check, and a late message would show an old status). | Accepted (2026-12-09) |
| D-46 | 2026-12-10 | Tests, comments and documents in the repository analysis (FR-12, FR-13), amending D-36 and D-37. Technologies and datasets leave out the files that belong to a repository's tests: paths inside a folder named `test`, `tests`, `testdata`, `fixtures`, `__tests__` or `__fixtures__` in any letter case, and the pytest files `test_*.py`, `*_test.py` and `conftest.py`. Manifests are read among the inventory's other files and datasets are looked for among the other tracked files; the inventory and the contributors keep the test files. In the text that dataset detection searches, a link to a Kaggle, Hugging Face or UCI dataset counts on every line, but a loader call or a download command counts only in code and in READMEs: not on a line of a Python file or shell script that holds only a comment, and nowhere in a Markdown or reStructuredText document other than a README. Notebooks keep every line. Each sync recomputes the facts (D-43), so a repository's next sync applies these rules and no migration is needed. When step 6 indexes the test files with the rest, their chunks should say that they come from tests, so that an answer does not cite a fixture as something a project uses. | The dry run of the Phase 1 demo on 2026-12-10 linked this project's own repository and stored 15 datasets and 2 technologies that the project does not use. 13 of the datasets appeared only in `backend/tests/`; MNIST also appeared in a comment in `dataset_rules.py` and `crops.csv` in an example in D-37; Node.js and the uv image came from `backend/tests/fixtures/manifests/Dockerfile.fixture`, which the manifest pattern `Dockerfile.*` matches. Tests feed made-up inputs to the code under test, so their manifests and data say nothing about what the project uses, but they are still work that people did, which the inventory and the contributors keep showing. A call on a comment line is commented-out code or an explanation, neither of which runs, while a link in a comment usually cites where the data came from. A specification or a design note shows calls as examples, while a README tells a reader how to run the project and is where FR-13 looks for mentions. A notebook's raw JSON cannot tell a comment in a code cell from a Markdown heading, and D-37 keeps notebooks as raw text for their line numbers. On fresh clones of the three public demo repositories (stripe-samples/accept-a-payment, justmarkham/pandas-videos and pytorch/examples) the rules remove nothing; on this project's repository they remove the 15 datasets and the 2 technologies. | Leaving out only fixture folders for manifests (made-up inputs such as a parser's sample `pom.xml` kept directly in a test folder would still count); also leaving out `spec` and `e2e` folders (`spec` also names folders of API specifications, and in the demo repositories these folders name no technology or dataset); dropping comment lines altogether (loses the links that cite a dataset's source); searching only READMEs among documents (loses dataset links in files such as `DATA.md`); finding comments after code with Python's `tokenize` (more code for a rare case, and no help for shell scripts); skipping files whose names end in `.fixture` (this repository's own convention, not a general one). | Accepted (2026-12-10) |
| D-47 | 2026-12-10 | Demo repository stories (D-19, D-39). Each seeded repository of `technova-demo` is a story folder in `data/demo_repos`, named after the repository. `repository.toml` holds its description, topics, milestones, issues, pull requests and releases; `commits` holds one folder per commit, taken in name order, with `commit.toml` (the author's commit email, the date with its time zone, the message, and when needed the branch, the branch the commit merges, a tag and deleted paths) beside the full text of each file the commit adds or changes. `scripts.publish_demo_repos` reads the stories it is given and checks them against `data/seed/hierarchy.toml` before it sends any request, listing every broken rule: each author is a commit email of someone in the hierarchy; dates rise in folder order; the first commit is on `main`; a branch starts from `main` and ends with a commit on `main` that merges it, changes no files and carries the message GitHub writes for the merged pull request; the issues and then the pull requests are numbered in order from 1, with one pull request per merge, listed in merge order; every `#N` in a message or a body names an issue or pull request of the story, and no closing keyword names an issue the story leaves open; milestones and release tags exist where they are named; labels are GitHub's default ones; Python files compile and TOML files parse; nothing is under `.github/workflows/`. The script builds the history in a temporary folder with git, with the story's author and date as both author and committer, and publishes each story once: it stops if the repository exists, creates it as a public repository, sets its topics, creates the milestones (due at noon UTC on the story's date) and the issues with their labels and milestones, pushes `main` as it was before each merge together with the merged branch and opens that pull request, then pushes `main` and the tags, closes the issues and milestones that the story closes, creates the releases in story order and reports how many pull requests GitHub shows as merged. Every request that writes waits one second first. A failure after the repository is created stops the script with a message to delete the repository before running it again. Only commits and tags carry the story's dates; issues, pull requests, milestones and releases are dated when the script runs. A unit test checks every story in `data/demo_repos` against the rules and the seed hierarchy. `.gitattributes` marks `data/demo_repos` as vendored, so GitHub leaves the story files out of this project's language statistics; the repository analysis does not read `.gitattributes`, so when this project's own repository is analysed, the stories' manifests still add their technologies, MongoDB among them. The first story is the Payment Service: 19 commits from August to December 2026 by Vikram Singh and Priya Nair of Payments, Rohan Das of Platform and Kavya Iyer, who supervises both teams. It starts on MongoDB, decides to move to PostgreSQL in issue 4 and ADR 0001, moves on a branch merged as pull request 7, releases v0.1.0 and v1.0.0, and has two open issues for v1.1. `data/demo_repos/README.md` lists what EnterpriseMind should answer about it. | Story files are plain text that can be reviewed like code, and they build the same history every time, so the demo questions and the benchmark have known answers (D-19). Checking every rule before the first request means a mistake costs nothing on GitHub, where a half-published repository has to be deleted by hand. git accepts any author and committer date, while GitHub gives issues, pull requests, milestones and releases the time of the request. A push that brings a pull request's commits into its base branch marks the pull request merged and keeps the merge commit the story wrote; merging through the API would add a merge commit of GitHub's, dated today. GitHub reads a milestone's due date in Pacific time, so midnight UTC would show the day before. GitHub asks for at least a second between requests that create or change content, and faster ones can trip its secondary rate limit. A push that adds a workflow file needs a permission the demo token does not have (D-39), and a workflow would run the demo code on every push. A repository that is never changed after publishing stays what its story says; a story is changed by deleting its repository and publishing it again. | Generated random histories (no known answers); merging pull requests through the API (a merge commit by GitHub, dated today); pushing the whole history before opening the pull requests (GitHub refuses a pull request whose branch is already in its base); updating published repositories in place (the script would compare histories, and rewriting a pushed history breaks existing clones); patches instead of whole files (harder to read and to review); labels made for each story (GitHub's default labels are enough). | Accepted (2026-12-10); amended by D-48 and D-49 |
| D-48 | 2026-12-19 | Files marked vendored or generated (FR-11), amending D-36, D-37 and D-47. Besides the folders and minified files of D-36, the analysis leaves out the tracked files that a repository's `.gitattributes` marks `linguist-vendored` or `linguist-generated`, by the bare name or with `=true`: the marks that GitHub's language statistics read. Marked files stay out of the inventory, the manifests and the datasets, and so out of the files step 6 indexes; contributors keep all their commits, but their changes to marked files are not listed. One `git ls-files` with the attribute pathspecs `:(attr:linguist-vendored)` and `:(attr:linguist-vendored=true)`, and the same two for `linguist-generated`, lists the marked files, so git applies its own pattern rules and a later line such as `third_party/ours/** -linguist-vendored` takes a mark off again. This repository marks `data/demo_repos/**` (D-47), the stories' README included, because it describes what each story uses, datasets among them, and every dataset mention in a README counts (D-46). Measured on `main` at d6fd94d, this repository's analysis gives 209 files, 21 technologies and 0 datasets with this rule, against 297 files, 25 technologies and 0 datasets without it; the four extra technologies were MongoDB, pymongo, mongomock and psycopg from the Payment Service story. The synced clones of stripe-samples/accept-a-payment, justmarkham/pandas-videos and pytorch/examples mark no files, so their facts do not change. Each sync recomputes the facts (D-43), so no migration is needed. | FR-11 asks the system to skip vendored and generated content, and `.gitattributes` is where a repository says which of its files are vendored or generated; reading the same marks as GitHub keeps the analysis in line with the language statistics GitHub shows for the repository. The demo stories keep other repositories' manifests and data inside this one, and the stories still to come include datasets, which would bring back to this repository the datasets that D-46 removed. git already implements attribute matching, with `**`, folder patterns and marks taken off by later lines, and a second implementation could disagree with it. | Leaving out `data/demo_repos` by name (fits only this repository); parsing `.gitattributes` in Python (repeats git's rules, with room to differ); `git check-attr` for every tracked path (the paths would go on the command line, which has a length limit, or on standard input, which `run_git` does not take); also applying linguist's built-in lists of vendored and generated paths (hundreds of patterns that would change every repository's facts, where D-36's folders cover the common cases); moving the stories to a repository of their own (D-47 keeps them next to the scripts and tests that check them); keeping the gap as a known issue (the next stories would add their datasets to this repository's facts). | Accepted (2026-12-19) |
| D-49 | 2026-12-22 | The other five seeded stories (D-19), amending D-47. `data/demo_repos` also holds `auth-service`, `inventory-api`, `crop-prediction`, `ml-pipeline` and `smart-attendance`: 59 commits from March to December 2026 by members of all four teams and their supervisors. Each one is written so that questions of Appendix A have a known answer. The Auth Service (Platform; FastAPI, PostgreSQL, Redis) is finished at v1.1.0, for questions 5 and 7. The Inventory API (Platform; TypeScript, Express, PostgreSQL, Redis) is halfway to its second milestone, for question 3; Vikram Singh of Payments wrote two of its commits and still gets the neutral reply about it, because access follows teams. Crop Prediction (Analytics; scikit-learn, Streamlit) uses a Kaggle dataset, a UCI dataset and a file of its own, for question 6. The ML Pipeline (Machine Learning; TensorFlow 2.17) learns from the same Kaggle dataset, so that only the head of Data Science and the organization manager get the full answer to question 9; it keeps a second dataset with DVC and has no README, for question 10. Smart Attendance (Machine Learning; Flask, OpenCV, TensorFlow 2.12) is the work of Ananya Gupta alone and ends on 2026-07-09 with its last milestone overdue, for questions 1, 11 and 14, and it gives question 8 a second TensorFlow version. The data files in the stories are made up, real datasets are only linked, and Smart Attendance holds no photos: its tests draw their faces. Three rules join those of D-47: JSON files and notebooks parse; a story has no `.gitattributes`; and git adds every file of every commit when the history is built, so a story's own `.gitignore` cannot drop one. `data/demo_repos/README.md` lists the expected answers of every story. | The Payment Service covers questions 2, 4, 12 and 13. The other questions need a finished project and a stalled one, a second programming language, datasets, two teams that share a dataset, and a repository with one author. Answers that are fixed before a story is published let the demo and the benchmark (Section 9) be checked against them. The analysis skips a manifest it cannot parse, so a broken `package.json` would quietly take away a story's technologies. A story's `.gitattributes` would also apply to the copy of the story in this repository, where it could take off the vendored mark of D-48. Machine learning projects usually tell git to ignore their data folders, and `git add --all` leaves an ignored file out without an error. | A dataset kept with Git LFS as well as the one with DVC (GitHub blocks a push whose LFS files were not uploaded, which the publish script does not do, and LFS needs a `.gitattributes`; tests of the analysis cover LFS files); photos of real people or a public face dataset for Smart Attendance (personal data in a public repository); copies of the Kaggle and UCI files (other people's data, while question 6 only needs the links and the code that loads them); curated public repositories for these questions (no known answers, and real people's work). | Accepted (2026-12-22) |
| D-50 | 2026-12-23 | Last commit in status answers (FR-32). An answer about a project's status gives the date of the last commit on the default branch as well as GitHub's last push, and goes by the last commit when it says whether the project is active. The last commit is the newest `last_commit_at` among the repository's `contributors` (D-37), so nothing new is stored, and commits by bots do not count. The clone holds only the default branch, so work on another branch shows only in the last push; this is why the answer gives both dates. | GitHub's `pushed_at` tells when somebody last pushed, not when the work was done, so a repository that was imported, mirrored or published in one go looks active on that day. The published Payment Service has its last push on 2026-12-19 and its last commit on 2026-12-04. Smart Attendance, whose last commit is from 2026-07-09, would look active on the day it is published, and question 1 of Appendix A asks about exactly that project. | Going by the last push alone (wrong for repositories published in one go); asking GitHub for the newest commit (one more request per repository, for a date the clone already gives); a `last_commit_at` column in `repositories` (a second copy of what `contributors` holds); counting commits by bots (an automatic dependency update does not mean that anybody works on the project). | Accepted (2026-12-23) |
| D-51 | 2026-12-23 | Demo projects and public repositories (D-18, D-19). `data/seed/projects.toml` lists 19 projects of the four teams, each with its description, declared status, members and repositories. They link the six stories of D-47 and D-49 and 24 public repositories, the 30 of Phase 1. `scripts.seed_demo_projects` adds them through the functions behind the API, in the access scope of each project's first member, and every link requests a sync. A project that exists keeps what it says and only gets the members and repositories it lacks, so the script can run again. The public repositories are small (the largest is 42 MB on GitHub); Java, Go, TypeScript, JavaScript, Rust, SQL and Python are among their languages, six of them hold data files and two are archived. Each has a README, and none depends on FastAPI or TensorFlow or does face recognition, because the stories have known answers to questions about these. All but one belong to an organization, have an open licence and several authors. The exception, `justmarkham/pandas-videos`, belongs to one person and names no licence; it stays because the demo runbook uses it, and it is a second right answer to question 11 of Appendix A. The authors of the public repositories are real people. Their names and commit addresses are stored only in the local database, as for any linked repository, and none of them is linked to a user. Only two projects declare a progress: the Payment Service (80%) and the Auth Service (100%). Smart Attendance still says in progress months after its last commit, so a status answer has to weigh the two (D-50). On 2026-12-23 the script added 16 projects and 27 links to the development database, which held the runbook's projects, and the workers synced all 31 linked repositories without a failed job; what they stored agrees with the answers in `data/demo_repos/README.md`. | The functions behind the API check the rights, the address, the 300 MB cap and that the repository is public, so the seed cannot store a link that a person could not have made. Acting as the first member keeps each project in that person's team and gives `created_by` a real value. Known answers that stay right keep the demo and the benchmark (Section 9) checkable. The declared values are typed by hand, as a team would type them, and answers show them as declared (NFR-14). | Linking the repositories by hand on the docs page (30 links after every reset of the database); inserting the rows directly, as `scripts.seed_hierarchy` does (skips the checks and needs GitHub's details in the file); a script that calls the API over HTTP (needs the server running and a sign-in per person); acting as the Org Manager (one person would have added every project); public repositories that use FastAPI or TensorFlow (the known answers would change). | Accepted (2026-12-23) |
| D-52 | 2026-12-23 | Step 6 in six parts, and what it leaves for Phase 2, amending D-25 and Sections 3.2, 6.2 and 6.3. The parts are the model service (6a), the text pieces (6b), the search index (6c), search (6d), the fact queries (6e) and the knowledge graph (6f). Two things wait for Phase 2: the texts of issues, pull requests and releases in the search index, and recording which file imports which library (`IMPORTS`), the second half of D-25. D-11, D-25, D-27 (amended by D-53) and D-50 are accepted with this plan. | No Phase 1 question needs either of the two. The six core question types use only what is already stored about issues, pull requests and releases (titles or tags, states and dates), and only question 7 of Appendix A [P2] asks about imports. The demo data holds about 9,600 such texts, nearly all from the public repositories, and all of them would have to be embedded. | Doing both now (more to build and to index, for questions that come in Phase 2); leaving them out for good (questions 7, 12 and 13 of Appendix A need them). | Accepted (2026-12-23) |
| D-53 | 2026-12-23 | The model service (Sections 3.6 and 8.2, D-10), step 6a, amending D-27. `model_service/` is a small FastAPI app with packages of its own. `POST /embed` takes up to 64 texts and their kind, `query` or `passage`, and returns a vector of 768 numbers for each; a query gets the instruction that the model card asks for. `POST /rerank` takes a query and up to 64 passages and returns a score from 0 to 1 for each. `GET /health` names the device in use. Both models read at most 512 tokens and ignore the rest, so chunks have to be shorter than that. One request at a time uses the models. They are loaded and used once before the service opens its port, so an open port means that it is ready. Both always run on the device that `MODEL_DEVICE` in `.env` names, `cuda` (the default) or `cpu`; nothing moves from one to the other by itself. The image holds both models at fixed revisions, so the service starts without the internet. Its memory limit is 2 GB, not the 1 GB planned before. The tests run without PyTorch, with a stand-in for the models, and so does CI; the tests marked `live` check the real models in the running container. | One service holds one copy of the models for the API and the workers, and only its image needs PyTorch. With both models and the language model working, the GPU used 6.3 GB of its 8 GB (Appendix B), so moving to the processor by itself would be code for a case that does not occur, and a setting is enough. On the laptop, the vector of a question and the ranking of 50 passages took 0.3 s together, and 0.8 s while the language model wrote an answer and other chunks were embedded; about 160 chunks are embedded per second. On the processor, ranking 10 passages takes about 1 s, and the vectors are the same as the GPU's (similarity above 0.999). PyTorch, its code for the GPU and the reranker's vocabulary need about 1.6 GB of memory: with a limit of 1 GB the container read its libraries from disk again and again and did not finish the speed test in 70 s, which takes 6 s now. | Moving to the processor when the GPU is full, as D-27 proposed (loads the models a second time in the middle of a question and hides why answers are slow); loading the models in the API and in the workers (a copy of both models on the GPU for each process); downloading the models at the first start (needs the internet on the day of the demo if the volume is lost); FlagEmbedding instead of sentence-transformers (brings training packages that the service does not use). | Accepted (2026-12-23) |
| D-54 | 2026-12-23 | How files are cut into chunks (Section 6.3, FR-14), step 6b, amending D-25. A chunk ends after 60 lines or 400 estimated tokens, whichever comes first. The estimate counts one token per symbol and one for every four letters of a word, rounded up, so the backend needs no tokenizer. If a function, a member of a class or interface, another statement of the file, a notebook cell or a Markdown heading starts inside the chunk, the chunk ends before the last of them. Otherwise one part is too long for a chunk, and the next chunk repeats the last lines, at most 10 and at most a quarter of the chunk. tree-sitter finds the statements in Python, JavaScript, TypeScript and Java, also around code that it cannot parse, and the comments and decorators directly above a statement stay with it. Files in other languages and reStructuredText are cut by length only. A header names the repository, the path and the functions, classes and headings that the lines belong to, with at most 200 characters of names, so a chunk from the middle of a function still says where it is. Notebooks give the source of their cells without the outputs, and no line numbers, because GitHub shows none. JSON files and files of no known language are left out, except a README without an extension. Of a line only the first 10,000 characters are kept. | Both models ignore what follows their first 512 tokens (D-53). Measured on 2026-12-23 over the 31 synced repositories (2,669 files): of chunks of 60 lines 53% were too long, and the embedding model never read 15% of the text. With this rule 0.7% of 8,738 chunks are too long, header included, and 0.4% of the text is not read, nine tenths of it in single long lines. Cutting all files takes about a second. For 24 questions whose right file is known, by vectors alone, the right file came first 18 times with this rule and as often with 60-line chunks, because the demo files are short; 16 times without the names in the header; and 15 times without a header or with one function per chunk. | Chunks of 60 lines without a limit on tokens, as Section 6.3 said before (lose 15% of the text); one function per chunk (12,228 chunks, 18% of them under five lines, and worse results); counting with the tokenizers of the models in the backend (exact, but one more package and the files of both models) or in the model service (one more request per file); finding the headings of reStructuredText (25 files in 3 of the 31 repositories). | Accepted (2026-12-23) |
| D-55 | 2026-12-23 | The search index (Sections 3.2, 3.3, 3.5, 6.1 and 6.3, FR-19), step 6c, amending D-41, D-42 and D-44. When a job's facts are stored, the index-worker reads the files of the inventory as they are in the job's commit, with one `git cat-file --batch`, cuts them into chunks (D-54) and compares these with the chunks that the Qdrant collection `chunks` holds for the repository. The id of a chunk is made from the repository and from all that the chunk holds, so a chunk that did not change has the id it had before. The worker embeds the chunks whose ids are missing, stores them with the job's commit, and then deletes the chunks that the files no longer give. After that it finishes the job as D-44 says, unless a newer job has caught up in the meantime, so `indexed` now means that the facts and the search index are this commit's. The id also holds `INDEX_VERSION`; raising it makes the next sync of each repository embed everything again, for example with another embedding model. `knowledge.updated` carries `chunk_count`, the number of chunks that the index holds for the repository. The lists of changed and deleted paths are no longer needed, so `repo.snapshot.ready` carries only the commit, and `repo_files` gets no `is_indexed`. A chunk names its repository by GitHub's id and holds no team, department or organization: before each search PostgreSQL lists the repositories that the user may see at that moment, and the Qdrant query keeps only their chunks. The chunks of a repository that no project links any more stay, like its facts (D-35), but no search reaches them. Qdrant makes the BM25 vector itself, from the header and the text with the words of names such as `capturePayment` added. It makes the int8 copies of the dense vectors only once a segment of the collection holds more than 10 MB of them; the segments are smaller today, so searches compare the full vectors. | Who may see a repository changes when a project links or unlinks it. With `team_ids` in the chunks, the old team could still find them until every copy was changed; the list from PostgreSQL is right for the next question, and it is one short query. Comparing also repairs what an earlier run left behind: a worker that stopped halfway, a file added and deleted while two syncs overlapped (D-44), or chunks cut by an older rule. Cutting is cheap and embedding is not: cutting the 2,695 files of the 31 repositories takes about a second, and their 8,821 chunks needed 41 s to embed. A sync of all 31 repositories that filled the index took 231 s on the laptop (2026-12-23), and a repository without new commits added and deleted nothing. Qdrant then used about 250 MB of memory. The files come from the commit because the analysis-worker does not wait: it may already have checked out a newer commit in the same clone. Old chunks go last, so a search during a sync finds the old or the new text of a changed file, not nothing. Qdrant takes `capture_payment` for two words but `capturePayment` for one, so a question about capturing a payment missed the second. | `team_ids`, `department_ids` and `org_id` in every chunk, as Section 6.3 said before (every link and unlink would have to change them); listing the changed paths with `git diff` since the commit that the index holds (needs a full rebuild for each case it misses, such as a first sync, a commit that is gone or a new cutting rule); deleting and writing all chunks of a repository at every sync (embeds everything again, and a search in the meantime finds nothing); a `git worktree` for each job, or a lock on the clone (more disk, or one worker waiting for the other); a BM25 package in the backend (one more dependency for what Qdrant does itself). | Accepted (2026-12-23) |
| D-56 | 2026-12-24 | Search (Sections 3.4 and 3.5, FR-36), step 6d, working out D-10 and D-11. `ChunkSearch` in `app/retrieval/vector_search.py` finds the chunks that fit a question. First PostgreSQL lists the repositories in the user's access scope (D-55); if there are none, the search ends there. One Qdrant query then searches the chunks of these repositories by meaning (dense vectors) and by words (BM25). The filter is part of the query and holds inside both searches, so chunks of other teams never take any of the 30 places that each search has. Qdrant merges the two lists into one of 30 with reciprocal rank fusion. Its constant is 60, so a chunk that both searches found comes before every chunk that only one of them found. The search by meaning weighs 1.001 and the search by words 1, because Qdrant returns chunks with equal scores in a different order each time. Last, the reranker scores the 30 chunks. It has a second vote and does not decide alone: a chunk's place in the merged list and its place by the reranker's scores are added up, and the smallest sum comes first; of equal sums, the one that the search put first. `scripts.search_as_user` prints what a person finds. `scripts.measure_search` measures how early the right chunk comes, with questions whose answers are known. `evaluation/benchmark` holds two files of such questions, each with the files and lines that answer it: 30 questions written for this purpose, and 106 such as "What does find_user_by_email do?" about functions and classes that only one file defines, up to five from each of 24 repositories, drawn at random once. A chunk is right when it comes from one of these files and holds the noted words of one of these lines. | The scores of the two searches and of the reranker cannot be compared with each other, but places can. Measured on 2026-12-24 with the mean of 1 / place of the first right chunk (MRR, Section 9.2), for the written questions and for those about names. Asked by the organization manager, who sees all 31 repositories: by meaning alone 0.61 and 0.66, by words alone 0.53 and 0.76, merged 0.65 and 0.80, and with the second vote 0.67 and 0.85. Of the names, the second vote moved the right chunk up for 22 and down for 5; of the written questions, up for 9 and down for 6, which may be chance. Asked by a member of the team that links the repository: merged 0.66 and 0.84, and with the second vote 0.67 and 0.87. One of the member's first ten chunks is then right for all 136 questions, and for 131 without the second vote. A search takes about 0.2 s on the laptop, most of it in the reranker. Each of the 12 people of the demo hierarchy asked the 30 written questions, and none of the 11,520 chunks that came back was from outside their scope. Once the collection is large enough for the int8 copies of D-55, the search by meaning also has to ask Qdrant to check its best matches against the full vectors (`rescore`), because the copies are less exact. | The reranker deciding alone, as Section 3.4 said before (also 0.85 for the names, but 0.60 for the written questions, where it moved the right chunk down 11 times and up 9 times); no reranker (0.17 s faster, but the names stay at 0.80); Qdrant's own constant of 2 for the fusion (the first chunk of one list then comes before a chunk that both searches found at places 3 and 4; 0.62 and 0.84 before the second vote); telling BM25 the average length of the chunks, 111 words, instead of the 256 that Qdrant assumes (no gain: 0.61 and 0.86 with the second vote); checking the scope after the search (chunks of other teams would take the places, and a question could find nothing although the user's own repositories hold the answer). | Accepted (2026-12-24) |
| D-57 | 2026-12-24 | Facts about a project (Sections 3.4 and 6.1, FR-31 to FR-37), step 6e, working out D-16, D-23 and D-50. The questions of Phase 1 that need no search are answered by fixed SQL queries: which project a name means, its state, people, technologies, datasets and files. `app/retrieval/sql_templates.py` holds the queries and `project_facts.py` runs them. A name is compared by its letters and digits, so "crop-prediction" finds Crop Prediction, and the name of a repository finds the projects that link it. All queries about one project start with the same lines, which keep the project only if its team is in the access scope. A project outside it gives the same empty answer as one that does not exist. Technologies, datasets, files and checklist items come with a link to the file on GitHub, and to the line where one is known, at the commit of the repository's last sync. *Status:* a project is completed when it is declared so, archived when all its repositories are, active when its last commit (D-50) is at most 90 days old, and otherwise inactive. *Completion* is a range, from the lowest to the highest of up to four signals: the declared progress (100% when a project is declared completed without a number), the closed milestones, the closed issues and the ticked items of the README checklist. Issues alone give no estimate. A release has no total to compare it with, so releases give no percentage, and the answer names the latest one beside the range (amends FR-33). The analysis-worker stores the checklist items of the README in the repository's top folder in a new table, `readme_checklist_items`, each with its line and without examples in code blocks, so an answer can name what is still open. *People* are the declared members and the authors of the commits, marked as such. An author whom the user may not see (D-31) appears only with the name in git and the number and last date of the commits, not with role and team. Authors who are no user, or not a visible one, are told apart by their name in git. `scripts.show_project_facts` prints all this as a demo person sees it. | Fixed queries give the same answer every time and cannot read past the scope; the model only chooses one and puts the result into words. The signals differ, and each can mislead: the Payment Service declares 80%, while two thirds of its milestones, issues and checklist items are done. A range shows that and needs no weights. People keep opening issues for software that is long in use, so the closed ones alone say little: the repository of Vision Models has closed 768 of 1,720. The 90 days divide the demo data clearly: on 2026-12-24 the last commit of every project that is not declared completed was at most 30 or at least 168 days old. Counting rows is exact, while a model that counts boxes in a text can miscount. Many people commit with more than one address: 97 names in git have several within one project, and would each be listed more than once. Checked on 2026-12-24: the answers for the six stories are the ones that `data/demo_repos/README.md` gives, and when each of the 12 people of the demo hierarchy asked for the facts of each of the 20 projects, none of the 23,086 facts that came back was from outside their scope. A query takes 1 to 5 ms on the laptop. | One percentage, as the mean of the signals or with weights (hides that the signals differ, and nobody could justify the weights); an estimate from issues alone (Vision Models would be 45% complete); measuring a milestone by its closed issues (counts the same issues twice); finding the checklist in the search index, as Appendix A said before (the model would have to count the boxes); a scope check of its own in every query (one could be forgotten); leaving out the authors whom the user may not see (GitHub shows them to everyone, and "who is working on it" would get half an answer); showing their role and team (would tell a member who works in other teams). | Accepted (2026-12-24) |
| D-58 | 2026-12-24 | The knowledge graph (Sections 3.3 to 3.5 and 6.2, FR-19, FR-51), step 6f, working out D-16. The graph in Neo4j is a copy of what PostgreSQL holds: the hierarchy, the projects with their people and repositories, and what the syncs found. `app/knowledge/graph_mapping.py` has the SQL query behind each kind of node and relationship, and `graph_writer.py` writes the results; a node has the id of its row. One copy writes the departments, teams, people, projects and repositories and all connections between them anew, and for each repository that it is given also the files, technologies and datasets. It is a single Neo4j transaction, so a copy that fails leaves the graph as it was. The index-worker makes a copy when the search index holds the job's commit (D-55), and tries the job again if Neo4j does not answer. The API makes one after each edit, once it has sent its reply. If Neo4j does not answer then, the edit stays stored, the log says so, and the next edit or sync brings the graph up to date. A lock in PostgreSQL makes copies run one after another, so the last one always holds the newest state. `scripts.rebuild_graph` empties the graph and copies everything. *Access:* the graph can be behind, so it does not decide what a user may see. Before each query PostgreSQL lists the projects, repositories and people that the user may see at that moment, and the query passes only through these and through the teams in the access scope. *Queries:* `app/retrieval/cypher_templates.py` holds two, and `project_graph.py` runs them: what surrounds a project (its team, department, people, repositories and what these use), and which technologies and datasets it shares with other projects in scope, each with the version and the file and line that show it. Shared datasets come first, then what the fewest projects share. `scripts.show_project_graph` prints both as a demo person sees them. *Changes to Section 6.2:* a library is a `Technology` node with the category `library`, as in PostgreSQL, so `Library` goes and `DEPENDS_ON` becomes `USES`. The people in the graph are the users of the system, not the other authors of commits, whom only the answer about people names (D-57). `MODIFIED` and the numbers on `CONTRIBUTED_TO` are stored, but no query reads them before question 7 of Appendix A in Phase 2. *Tests:* the integration tests empty the graph, so they use a small Neo4j of their own, `neo4j-test` in `docker-compose.yml`, which runs only for them and keeps its data in memory. | A copy can always be written again, so an update that was missed repairs itself. Working out which connections an edit changed would save next to nothing: with the demo data (3,235 nodes and 4,063 relationships) a copy takes about 60 ms after an edit and 0.1 to 0.2 s after a sync, and the whole graph is built in under 3 s. Edits do not wait for it: on the laptop they were answered in about 10 ms, also while Neo4j did not answer. With the lists from PostgreSQL an outdated graph can leave something out, or show an old connection between two things that the user may see, but nothing from outside the scope, such as a project that moved to another team. Both queries could be written in SQL too. The graph is what the graph page draws (FR-65), and what the paths of Phase 2 follow, such as from a person over the changed files to a library. The other authors would add 1,222 names from outside the organization to the 12 people of the demo hierarchy. Checked on 2026-12-25: for each of the 12 people and 20 projects the graph gave the same connections and shared items as plain SQL, 3,694 and 825, and none from outside the person's scope. Nisha Kapoor, who heads both teams, learns that ML Pipeline uses the same Kaggle dataset as Crop Prediction; Karan Malhotra of the Analytics team does not. A query takes under 10 ms on the laptop, and up to 0.3 s the first time. | Changing only the connections that an edit touched (a case of its own for each of the 13 edits of the API, and one that is forgotten leaves the graph wrong); letting the team in the graph decide alone what a user may see (shows too much while the graph is behind); updating the graph before the reply (an edit would hang for 30 s while Neo4j is off); sending each edit to a worker over Kafka (one more event and worker for 60 ms of work); all authors of commits as people; a second database in the same Neo4j for the tests (only in the Enterprise edition, D-20). | Accepted (2026-12-24) |
| D-59 | 2026-12-25 | The connection to the language model (Sections 3.6 and 8.2, D-20), step 7a. Step 7 has six parts: this connection (7a), the Planner Agent (7b), the evidence (7c), the answer (7d), the Ask API (7e), and follow-up questions with ratings (7f). `app/llm/ollama_client.py` sends a conversation to Ollama and yields the reply piece by piece while the model writes it. With a JSON schema, the model can only write JSON of that form. Each request asks for a context of 8,192 tokens, which the conversation and the reply share, for a reply of at most 700 tokens and for temperature 0, and keeps the model loaded for 30 minutes after it. Ollama may not shorten a conversation: one that is too long is refused. A refused request, a lost connection and a reply that is cut off fail with their reason, and none passes for a complete reply. When a caller stops reading, the request ends and the model stops writing. Ollama answers only on Windows itself, at `127.0.0.1:11434`. Containers reach it at `host.docker.internal`, but code in WSL2 does not, so the container `ollama-proxy` passes connections on from `localhost:11435`. It is nginx with a few lines of configuration in `docker-compose.yml`, and it is healthy only while Ollama is running. `OLLAMA_BASE_URL` and `OLLAMA_MODEL` in `.env` name the address and the model. `scripts.ask_model` sends one sentence, to see that the model answers. The unit tests use prepared replies; three tests marked `live` ask the real model, and only `uv run pytest -m live` runs them. | In pieces, an answer begins long before it is complete (NFR-04). By default Ollama leaves out the oldest messages of a conversation that is too long, and forgets the start of the prompt while a long reply grows. Asked for a number that the first message had told it, the model then said that it had not been told; an answer would miss evidence in the same way, without a sign of it. At temperature 0 the model always takes the likeliest word, so the same question with the same evidence gets the same answer: two questions, asked 12 times each, always got the same reply. Without a limit, a reply that goes round in circles would run until the context is full. Unless told otherwise, Ollama unloads the model after five minutes without a question. Loading it again delayed the first piece by 2.2 to 3.4 s on the laptop, and an answer should begin within 3 s. With the model loaded, the first piece came after about 0.05 s and the model wrote about 110 tokens per second, through the proxy as well as without it. The proxy's port is open only to programs on this computer, like Ollama's own. nginx answered 304 of 304 requests, up to 25 at once, within 0.01 s each, and uses 5 MB of memory. | Letting Ollama answer the whole network with `OLLAMA_HOST` (it asks for no password); mirrored networking for WSL2 (changes how every port of WSL2 and Docker Desktop is reached, with known faults); Ollama in WSL2 or in a container (its memory would count towards the 8 GB of WSL2, D-29); the `ollama` Python package (one more dependency for a single kind of request, which httpx can send); `nc` instead of nginx (with several requests at once, a connection hung for more than 20 s). | Accepted (2026-12-25) |
| D-60 | 2026-12-26 | The Planner Agent (Sections 3.4 and 7.2, FR-32 to FR-37, FR-52), step 7b, working out D-16. The language model reads a question and writes a plan as JSON: what the question asks about, as one to three of nine topics, and the project that it names. For a list of files it adds the language or the folder, and for a search the text to look for. Eight topics stand for one fixed query or search each: status, completion, people, technologies, datasets, file list, code search, and what a project shares with others (D-56 to D-58). The ninth, other, means that nothing can be looked up, and the reply will say what can be asked (7d). Most questions of Phase 2 in Appendix A belong there for now. `app/llm/prompts/planner.txt` holds the instructions: the meaning of each topic and 14 examples about made-up projects. `app/agents/planner.py` sends them with the JSON schema of a plan and checks what comes back: a topic counts once, "our project" names no project, "JS" becomes JavaScript as in the file inventory, and fields that no topic of the plan uses are emptied. *Finding the project:* the model only copies the name from the question. `app/retrieval/project_names.py` looks for it among the projects in the access scope and their repositories. Capital letters, hyphens and words such as "our" or "repo" make no difference. If no project has the name, the closest one counts, as long as the two are at least 85% alike, which allows for a typing mistake (amends D-57). If the plan names no project, code looks in the question for the own name of a project in scope. A name that is not found gives the same result whether the project is hidden or does not exist. *Measuring:* `evaluation/benchmark` holds 165 questions with their right plans: 105 that were used to improve the instructions, and 60 that were first asked when these were final. `scripts.measure_planner` compares the plans, and `scripts.show_plan` prints the plan for one question of a demo person. Phase 2 adds person, technology and time range to the plan, and the fine-tuned model learns to write it (T1). | A small model does best with one small task. Here it only says what a question is about. It is never told which projects exist, so it cannot mention a hidden one, and a wrong plan can lead to a poor answer but not past the access scope. A question can have several topics, such as who works on a project and which database it uses, so one intent per question would not be enough. Measured on 2026-12-26 with the base model, asked by the org manager: 56 of the 60 new questions got a right plan (93%). A plan took 0.3 to 0.4 s, and 0.6 s at most. Of the four others, "Why does the Payment Service use PostgreSQL?" got its technologies, which lack the reason; two that ask who else uses something got "other", although the graph has the answer; and a comparison of two projects got what the first one shares. Every name of the 20 demo projects and their 31 repositories found the right project, and so did 1,022 misspelled names of projects, each with one letter left out, doubled or wrong, or with two swapped. For six people who may see only some of the projects, the same names never found a project outside their scope. The instructions take about 960 of the 8,192 tokens. | Keywords instead of the model ("who" asks for people, but not in "who can log in?"); a classifier trained for the topics (one more model, and there is no training data yet); letting the model choose functions and their arguments (more freedom than eight queries need, and harder to check); giving the model the list of visible projects to pick from (a long prompt with the 150 repositories of Phase 2, and a small model can pick a wrong one); comparing names in PostgreSQL with `pg_trgm` (an extension for a list of a few dozen names); always taking the closest name (a question about a hidden Payment Service would be answered about the Auth Service). | Accepted (2026-12-26) |

---

## 12. Appendix A: Demo question catalogue

| # | Intent | Example question | Main sources | Phase |
|---|---|---|---|---|
| 1 | Availability / status | "Is the Smart Attendance project still active? When was it last updated?" | PostgreSQL (repo metadata, last commit, sync jobs, declared status) | P1 |
| 2 | Completion | "How complete is the Payment Service project?" | PostgreSQL (declared progress, milestones, issues, README checklist, releases) | P1 |
| 3 | Technologies | "What technologies does the Inventory API use?" | PostgreSQL `repo_technologies`, manifest evidence | P1 |
| 4 | Members | "Who is working on the Payment Service project?" | PostgreSQL `project_members`, Neo4j `CONTRIBUTED_TO` | P1 |
| 5 | Code files | "Which files handle user login in the Auth Service?" / "List the Python files in the ML pipeline repo." | Qdrant hybrid search + rerank; `repo_files` | P1 |
| 6 | Datasets | "Which datasets does the crop-prediction project use?" | PostgreSQL `repo_datasets` with path/line evidence | P1 |
| 7 | Expertise discovery | "Which contributors have strong evidence of relevant technical experience with FastAPI?" | Neo4j (MODIFIED files importing FastAPI, CONTRIBUTED_TO), manifests | P2 |
| 8 | Library usage | "Which projects depend on TensorFlow, and which versions?" | Neo4j `USES` with its version, PostgreSQL | P2 |
| 9 | Dataset reuse | "Is any other team using the same dataset as our project?" | Neo4j `USES_DATASET` (scope-filtered) | P2 |
| 10 | Documentation gaps | "Which projects in my team have no README or setup instructions?" | PostgreSQL file inventory, T3 profiles | P2 |
| 11 | Knowledge concentration risk | "Which repositories depend on a single contributor?" | Neo4j/PostgreSQL contributor shares | P2 |
| 12 | Recent changes | "What changed in the Payment Service since last week?" | Commits and PRs since date | P2 |
| 13 | Decision reconstruction | "Why did the Payment Service move from MongoDB to PostgreSQL?" | ADR file, PR, issue, commit messages (seeded repo) | P2 |
| 14 | Similar projects | "Is there already a project that does face recognition?" | Qdrant over README/summaries, scope-filtered | P2 |
| — | Permission demo | A member asks about another department's project and gets the neutral reply; the Org Manager asks the same and gets the answer. | Access Guard | P1 |

---

## 13. Appendix B: Hardware budget

### B.1 VRAM at query time (8 GB RTX 5070 Laptop)

| Item | Qwen3-4B (chosen) | Qwen2.5-7B (alternative) |
|---|---|---|
| Model weights, Q4_K_M | about 2.5 GB | about 4.7 GB |
| KV cache, 8k context, fp16 | about 1.2 GB (36 layers × 8 KV heads × 128 dim) | about 0.5 GB (28 layers × 4 KV heads × 128 dim) |
| CUDA context and runtime buffers | about 0.5 GB | about 0.5 GB |
| bge-base-en-v1.5 (fp16) + activations | about 0.5 GB | about 0.5 GB |
| bge-reranker-base (fp16) + activations | about 0.8 GB | about 0.8 GB |
| Windows display / other apps on dGPU | about 0.3 to 0.5 GB | about 0.3 to 0.5 GB |
| **Total** | **about 5.8 to 6.0 GB** | **about 7.3 to 7.5 GB** |

The 7B option technically fits but leaves under 1 GB, so a longer context or a second request would push Ollama to offload layers to the CPU. These are estimates from model sizes and architecture. Measured with `nvidia-smi` on 2026-12-23, while the language model was writing with a context of 8,192 tokens and the model service was working: Windows 1.1 GB, the language model 3.7 GB, the model service 1.5 GB, together 6.3 GB. NFR-08 allows 7 GB.

### B.2 VRAM during fine-tuning

Unsloth lists QLoRA minimums of about 3.5 GB for 3B and 5 GB for 7B. A 4B model at 4,096 sequence length with gradient checkpointing is expected at about 5 to 6 GB. All other GPU users are stopped during training.

### B.3 System RAM (16 GB)

| Item | Budget |
|---|---|
| Windows + background | 3.5 to 4 GB |
| PostgreSQL | 0.4 GB |
| Neo4j (heap 768 MB + page cache 512 MB) | 1.5 GB |
| Qdrant (90k chunks, int8 quantized) | 0.5 to 0.8 GB |
| Redis | 0.1 GB |
| Kafka (KRaft, heap 512 MB) | 0.8 GB |
| Backend API + workers | 1.0 GB |
| Model service (CPU side; D-53) | 2.0 GB |
| Ollama (CPU side) | 0.5 GB |
| Next.js | 0.5 GB |
| Browser for the demo | 1.5 GB |
| **Total** | **about 12 to 13 GB** |

On Windows, `.wslconfig` caps WSL2 (and therefore Docker Desktop) at 8 GB, which covers PostgreSQL, Neo4j, Qdrant, Redis, Kafka, the backend, the model service and Next.js (about 7 GB). Ollama and the browser run on the Windows side, outside that cap. The integration tests need a second, small Neo4j of 0.8 GB (D-58), which nothing else uses. The container that passes connections on to Ollama uses 5 MB (D-59).

### B.4 Disk

About 10 GB for 150 blobless clones plus checkouts, 5 GB for the language models, 13 GB for the image of the model service with its two models, up to 20 GB that Docker keeps for building images again, and 5 GB for databases. 60 GB free is recommended.

---

## 14. Appendix C: Traceability matrix

| Developer requirement (project chat) | Requirements | Decisions |
|---|---|---|
| 8 GB VRAM, 16 GB RAM | NFR-08, NFR-09, Section 7, Appendix B | D-09, D-10, D-17, D-27, D-29 |
| Windows machine | C-8, Section 3.6 | D-20, D-28, D-29, D-59 |
| No API keys; fine-tune an open model | Section 7 | D-08, D-09, D-12, D-13 |
| Five-level hierarchy, supervisor with several teams | FR-02 to FR-04, FR-50 | D-03, D-05, D-30, D-32 |
| Scope rules | FR-50 to FR-54, NFR-01 | D-05, D-06, D-16, D-31, D-33, D-35, D-45, D-55, D-56, D-57, D-58, D-60 |
| Public repos only | FR-06, FR-10 | D-01, D-02, D-34, D-35, D-36, D-37 |
| Profiles linked to hierarchy | FR-04, FR-05, FR-08 | D-04, D-38, D-43 |
| Required demo questions | FR-32 to FR-37, Appendix A | D-26, D-23, D-49, D-50, D-56, D-57, D-58, D-60 |
| Re-sync on push + manual Resync | FR-16 to FR-20 | D-07, D-44, D-45 |
| Kafka and multi-agent design, best UX and accuracy | Section 3.3, 3.4, FR-60 to FR-67 | D-14, D-15, D-16, D-40, D-41, D-42, D-43, D-44, D-45, D-60 |
| Solo developer | Section 10 | D-22, D-25 |
| 30% Phase 1 | Section 10.1 | D-22 |
| Demo scale | NFR-07 | D-18, D-19, D-39, D-47, D-49, D-51 |
| Clean, explainable code | NFR-11, `CLAUDE.md` | D-21 |
