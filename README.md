# EnterpriseMind

EnterpriseMind is an Organizational Digital Twin built from GitHub. People sit in a hierarchy (Org Manager, Department, Supervisor, Team, Member) and link the public GitHub repositories of their projects. Workers ingest those repositories through Kafka into PostgreSQL (facts), Neo4j (relationships) and Qdrant (dense and BM25 search). A LangGraph agent workflow answers questions with cited evidence, limited to what the asker's position in the hierarchy lets them see. The language model is a fine-tuned Qwen3-4B served locally by Ollama.

Requirements and design decisions are in [docs/SRS.md](docs/SRS.md).

## Setup on Windows

The code lives in WSL2 Ubuntu 24.04 at `~/enterprisemind`, not under `/mnt/c`. The data services run in Docker Desktop. Ollama runs as the Windows app and is needed from build step 7.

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

## Run

All commands run in a WSL2 shell from `~/enterprisemind`.

Start the data services after setting the passwords in `.env`:

```bash
cp .env.example .env
docker compose up -d
docker compose ps
```

All five services should show `healthy`. Neo4j Browser is at http://localhost:7474 and the Qdrant dashboard at http://localhost:6333/dashboard.

PostgreSQL and Neo4j store their passwords when their volumes are first created. Changing `.env` later does not change them; either change the password inside the database or remove the volumes with `docker compose down -v`, which deletes all stored data.

Run the backend and its checks:

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

The API answers at http://localhost:8000/api/health.
