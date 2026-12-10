# AGENTS.md — Agent Instructions

This repository contains the **Residencial Aurora** project (Agent Creation Challenge with Google ADK): a multi-agent virtual assistant exposed via an HTTP API at `http://localhost:8000`, where the model drives the conversation, while all critical condominium rules are enforced in code.

> **Project philosophy:** the model decides the path, the code decides what is allowed.

---

## 1. Inviolable Rules

1. **Never modify `dados/`**: the files in `dados/` (`apartamentos.json`, `areas.json`, `reservas.json`, `visitantes.json`, `regulamento.md`) are read-only and represent the initial state required by the evaluator.
2. **Never commit secrets, local databases, or worktrees**: `.env`, `var/`, and `.worktrees/` stay out of Git **and out of the Docker image** (`.dockerignore`; keys at runtime only, never in `ARG`/`ENV`). Only version `.env.example` (variable names only, without values).
3. **Mandatory stack**:
   - Python **3.12+** managed with **`uv`** (`pyproject.toml` and `uv.lock` versioned).
   - **`google-adk`** on the 2.x series, `>= 2.2.0`, with an **exact pinned version** (`==2.x.y`).
   - Gemini models via Google AI Studio (with optional Ollama support via `LiteLlm` controlled by `.env`).
   - **Container execution**: single Docker image (`Dockerfile` at the root) and `docker-compose.yaml` as the official way to run the API locally; Kubernetes is the future target using the same image. Therefore, the image follows the twelve-factor model (environment-based config, state only in `/app/var` on a volume, logs to `stdout`, graceful shutdown on `SIGTERM`) and runs **one replica, one process** while the database is SQLite and per-session locks are in memory.
4. **All 5 guarantees must be enforced in code (never only in prompts)**:
   - **G1 (Confirmation):** actions with a fee (`taxa > 0`) or access authorization (visitors) remain pending until answered at `POST /sessoes/{session_id}/confirmacoes`. Resubmission or a nonexistent `id` returns `409`. Actions without a fee/access grant (e.g., court with fee `0`, cancellation) do not ask for confirmation.
   - **G2 (Per-apartment isolation):** the apartment is fixed at session creation (`POST /sessoes`) and read by tools exclusively from session `state`. No tool may accept an apartment chosen by the model without validating it against the session, nor leak data from other apartments in responses or events.
   - **G3 (Persistence across restarts):** condominium data (`var/condominium.db`) and ADK sessions (`var/sessions.db`) persist in SQLite with `WAL` and `busy_timeout` (inside the container, in `/app/var` on a named volume; never a bind mount or network volume). Restarting the API preserves sessions, events, reservations, and visitors. `aurora-restaurar` restores reservations/visitors from `dados/`, preserves sessions, and never reuses previously issued reservation codes.
   - **G4 (Regulations queried, not preloaded):** the root agent does not receive the regulations in its instructions; questions are answered by querying only relevant excerpts from `dados/regulamento.md`, without polluting session events with chapters on unrelated topics.
   - **G5 (Exclusivity under concurrency):** at most one active reservation (`status = 'active'`) per `(area, date)`, guaranteed at write time (partial unique index `WHERE status = 'active'` + `BEGIN IMMEDIATE` transaction). Under simultaneous contention, both requests return `200`, one wins, and the other is declined normally.

---

## 2. Environment and Execution

The project includes a Dev Container in `.devcontainer/` (Python 3.12, `uv`, `sqlite3`, `jq`, ports `8000` and `8001`, and `host.docker.internal` for Ollama on the host). The Dev Container is the **development environment**; the API **runtime image** is separate, defined by the root `Dockerfile` and started via `docker-compose.yaml`.

```bash
# Start the Dev Container (builds the image and runs `uv sync` when `pyproject.toml` exists)
./scripts/devcontainer-up.sh

# Open a shell in the container or run a command directly
./scripts/devcontainer-shell.sh
./scripts/devcontainer-shell.sh uv run aurora-api

# Stop and remove the container
./scripts/devcontainer-down.sh

# Coding agents inside the Dev Container (Claude Code and Antigravity CLI)
./scripts/devcontainer-claude.sh [args]   # runs `claude --dangerously-skip-permissions` (YOLO) in the container
./scripts/devcontainer-agy.sh [args]      # runs `agy --dangerously-skip-permissions` (YOLO) in the container
./scripts/devcontainer-sync-agents.sh [--credentials]  # mirrors host config/skills/login/git
```

`claude` and `agy` come pre-installed in the Dev Container image. The scripts run the agents in YOLO mode and sync skills, `settings.json` (without hooks), Claude account/login (Keychain), Git identity, and this project's Claude sessions (bind mount) from the host; details in `.devcontainer/README.md`. `agy` still prompts for login on first use (`/login` in `claude` only if the Keychain copy fails). Login state is stored in the named volumes `aurora-dev-claude` (`~/.claude`) and `aurora-dev-agy` (`~/.gemini`), so it survives `devcontainer-up.sh --rebuild` and `devcontainer-down.sh`. No credentials enter the image or the repository. To clear logins: `docker volume rm aurora-dev-claude aurora-dev-agy`.

Expected commands for the `aurora` package (after Wave 0/1):

```bash
uv sync

# Official path: API in a container (Docker Compose)
docker compose run --rm api aurora-restaurar   # restores reservations and visitors in the volume
docker compose up                              # starts the API at http://localhost:8000 (Ctrl+C to stop)
docker compose down -v                         # stops and deletes the database volume

# Non-container development
uv run aurora-restaurar   # restores reservations and visitors to the state in dados/
uv run aurora-api         # starts the API at http://localhost:8000
```

Do not run both modes pointing at the same databases: the container uses the `aurora-var` volume, while `uv run` uses local `var/`.

---

## 3. Reference Documentation and Work Order

Before implementing any task, consult the design documentation:

- **Problem statement and API contract:** `README.md`
- **Design index and build waves:** `docs/design/README.md`
- **High Level Design (HLD):** `docs/design/hld.md`
- **Feature Design Docs (critical FDDs — G2, G5, G1, API):** `docs/design/fdd/README.md`
- **Spike plan (Wave 0):** `docs/design/spike/README.md`
- **Testing strategy by wave:** `docs/design/tests/testes.md`

### Execution Waves

| Wave | Focus | Main Docs |
| --- | --- | --- |
| **0 — Foundation & risk** | `uv` setup, `.env`, `infrastructure/config.py`, `infrastructure/llm/factory.py`, and confirmation spike with SQLite + restart | `00-fundacao.md`, `01-spike-confirmacao.md` |
| **1 — Data & knowledge** | SQLite schema + WAL + unique index, restore, regulation index/search, verification routes | `02-g3-persistencia.md`, `03-g5-exclusividade.md`, `04-g4-regulamento.md`, `08-r7-api.md` |
| **2 — Tools with guarantees** | Reservation, visitor, and regulation tools with G1, G2, and G5 built in | `05-g2-sessao-apartamento.md`, `06-g1-confirmacao.md`, `03`, `04` |
| **3 — Agents & runtime** | Root agent + specialists, ADK `App` and `Runner` | `07-r1-agentes.md` |
| **4 — Conversation API** | Session, message, confirmation, and event routes; restart and concurrency | `08-r7-api.md`, `06`, `02`, `03` |
| **5 — Validation & delivery** | 15-step evaluator script, static checks, and final `README.md` | `09-validacao-readme.md` |

### Target Code Structure (Clean Architecture)

Dependency rule: `interfaces/` and `infrastructure/` depend on `application/` and `domain/`; `application/` depends only on `domain/`; `domain/` imports no frameworks (no FastAPI, SQLAlchemy, Alembic, or ADK).

```text
src/aurora/
  domain/                      # Domain layer (pure Python, no frameworks; 1 class/responsibility per file)
    entities/                  # Immutable entities/VOs (apartment.py, area.py, reservation.py, visitor.py, ...)
    ports/                     # Internal contracts (condominium_repository.py, regulation_repository.py, seed_data_source.py)
    exceptions/                # Domain exceptions (aurora_domain_error.py, ...)
    validators/                # Pure input normalization & validation (area.py, iso_date.py, visitor_name.py)
  application/                 # Use cases (depends only on domain/; grouped by folder, 1 class per file)
    use_cases/
      restore_data/            # restore_condominium_data.py, initialize_condominium_data.py
      verification/            # list_apartment_reservations.py, list_apartment_visitors.py
      regulation/              # search_regulation.py
      reservations/            # list_areas.py, check_availability.py, reserve_area.py, cancel_reservation.py, list_my_reservations.py, *_outcome.py
      visitors/                # authorize_visitor.py, authorize_visitor_outcome.py, list_my_visitors.py
      conversations/           # (Wave 4) create_session.py, send_message.py, respond_confirmation.py, get_events.py
  infrastructure/              # Concrete adapters (implement domain/ports/)
    config.py                  # Environment variables and startup validation
    i18n/                      # Localized resident-facing messages (keys.py, loader.py, translator.py, locales/pt_BR.json)
    llm/
      factory.py               # Model factory (Gemini | Ollama LiteLlm)
    persistence/
      connection.py            # SQLAlchemy 2.0 Engine, WAL/busy_timeout/FK pragmas, and BEGIN IMMEDIATE
      models.py                # SQLAlchemy ORM models + partial unique index ux_active_reservation
      migrations/              # Alembic (env.py, versions/, programmatic runner)
      repository.py            # SqlAlchemyCondominiumRepository
      seed_loader.py           # JsonSeedDataSource (reads read-only dados/*.json)
    regulation/
      markdown_parser.py       # Parser for dados/regulamento.md (14 chapters, 96 articles)
      bm25_search.py           # Bm25RegulationRepository (deterministic 2-stage search)
    adk/
      session_service.py       # DatabaseSessionService with SQLite WAL + timeout
      tools/                   # (Wave 2) context.py, reservations.py, visitors.py, regulation.py
      agents/                  # (Wave 3) root.py, reservations.py, visitors.py, regulation.py
      runtime.py               # (Wave 3) ADK App and Runner
  interfaces/                  # Entry adapters (HTTP and CLI) + composition root
    http/
      schemas.py               # Pydantic v2 DTOs (EN fields, PT-BR JSON aliases for the evaluator)
      routes.py                # FastAPI routes (/saude, /apartamentos/..., /sessoes/...)
      confirmations.py         # (Wave 4) Translator for ADK confirmation pending states/responses
      app.py                   # create_app() and lifespan (dependency injection)
    cli.py                     # aurora-api and aurora-restaurar entrypoints
  cli.py                       # Re-export for pyproject.toml (aurora-api, aurora-restaurar)
scripts/
  ci/                          # Per-layer validation scripts (used locally and in CI)
    all.sh                     # Local orchestrator (hygiene + quality + security + tests [--container])
    hygiene.sh                 # Lockfile, C-01..C-03, C-11
    quality.sh                 # Ruff, Mypy, Import Linter, and marker coverage
    security.sh                # pip-audit (+ local gitleaks/trivy when available)
    tests.sh                   # pytest execution by layer (static, unit, integration, api, all)
  devcontainer-*.sh            # Dev Container scripts
  evaluator.py                 # 15-step validation (--mode docker | --mode local)
  container-tests.sh           # Container image and Compose CT tests
Dockerfile                     # API runtime image (multi-stage, non-root user)
compose.yaml                   # api service, aurora-var volume, port 127.0.0.1:8000
.dockerignore                  # .env, var/, .worktrees/, and files excluded from the image
.agents/skills/                # Project skills for agents (e.g., git-worktrees)
.worktrees/                    # Local development Git worktrees (excluded from Git/Docker)
deploy/k8s/                    # Kubernetes manifests (future)
var/                           # SQLite databases for uv run mode (excluded from Git)
```

---

## 4. Agent Conventions

- **Read before coding:** check the design doc and testing guide for the corresponding wave before proposing or editing code.
- **Ignore `docs/v2/` in v1:** do not read or consult files in `docs/v2/` during v1 development; that folder only holds backlog items and planning for v2/production, out of current scope.
- **Respect wave gates:** do not advance to a dependent wave without validating the definition of done for the current wave (especially the Wave 0 spike).
- **`[spike]` items:** anything marked `[spike]` in the design docs is a hypothesis until empirically validated against the pinned ADK version; once confirmed, update the respective doc.
- **Local testing and validation with subagents (mandatory before review/PR):** before sending code for code review or opening a PR, run local validations via `scripts/ci/` (`./scripts/ci/all.sh` or per layer: `hygiene.sh`, `quality.sh`, `security.sh`, `tests.sh`) using dedicated subagents (preferably via `uv run` inside the Dev Container or a Python 3.12+ environment).
- **Manual tests always with `.http`:** every new scenario delivers `.http` sequences and an idempotent `seed`, as specified in `docs/design/tests/testes.md` (Manual testing section).
- **Mandatory code review with a subagent:** upon completing any development task or wave — always after local validations pass — run a code review with an independent subagent before finishing or moving to the next stage.
- **Use of Git worktrees:** always use a dedicated `git worktree` (with its own branch) while developing each wave or deliverable, keeping the base branch clean. Every worktree **must be created under `.worktrees/<name>` inside the project** (follow the `git-worktrees` skill in `.agents/skills/git-worktrees/SKILL.md`). The current directory, `pytest`, the Docker build, and any script/check run from the root must ignore `.worktrees/`.
- **Commits:** always use semantic commits (Conventional Commits, e.g., `feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`, `ci:`) written in English (EN).
- **Language:**
  - **Communication and documentation:** in Portuguese (PT-BR).
  - **Code, tools, skills, and internal contracts:** always in standard English (EN) — modules, files, classes, functions, tools, skills (`.agents/skills/`), internal contracts, variables, types, tests, comments, docstrings, and internal logs. This also applies to the **database**: tables, columns, indexes, constraints, and stored values (such as `status`).
  - **External evaluator contract:** keep in Portuguese (PT-BR) only what is literally required by the specification/evaluator (HTTP routes, serialized API JSON keys via aliases/fields, read-only files in `dados/` (translation to internal names is handled in `seed_loader.py`), expected CLI commands, and resident-facing interactions/prompts).
