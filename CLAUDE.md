# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

`AGENTS.md` is the source of truth for inviolable rules (never modify `dados/`, G1–G5 enforced in code), stack, waves, and target structure. Do not duplicate that content here.

## Mandatory Development Workflow (Claude and Agents)

- **Worktrees:** always use a dedicated `git worktree` (with its own branch) created under `.worktrees/<name>` at the project root, following the `git-worktrees` skill (`.agents/skills/git-worktrees/SKILL.md`). Scripts, searches, and tests run from the root must always ignore `.worktrees/`.
- **Local tests and validations with subagents:** before sending code for review or opening a PR, run local validations via `./scripts/ci/all.sh` (or the per-layer scripts in `scripts/ci/`) using dedicated subagents.
- **Code review with a subagent:** after local validations pass, run a code review with an independent subagent before wrapping up or advancing.
- **Commits:** always use semantic commits (Conventional Commits) written in English.

## Current State (check with `git log` before assuming)

- **Wave 0 completed** (foundation + confirmation spike, Go on `google-adk[db]==2.2.0`; Docker image, Compose, `git-worktrees` skill, and modular CI with `scripts/ci/`).
- **Wave 1 completed** (Clean Architecture across `domain/`, `application/`, `infrastructure/`, and `interfaces/`; SQLAlchemy 2.0 + Alembic with WAL and partial unique index `ux_active_reservation`; `DatabaseSessionService` on SQLite WAL; regulation parser and BM25 search; verification routes `/saude`, `/apartamentos/{n}/reservas`, and `/apartamentos/{n}/visitantes`; `aurora-api`, `aurora-restaurar`, `scripts/evaluator.py --until 1`, and `CT-01`/`CT-02` operational).
- **Wave 2 completed** (use cases and ADK tools in `infrastructure/adk/tools/` with G1, G2, G4, and G5; `tests/fake_model.py` double and event fixtures in `tests/fixtures/events/`).
- **Next step:** Wave 3 (agents, `App`, and `Runner`). `spike/` is disposable ADK validation code (not part of the `aurora` package); `docs/design/spike/resultados.md` records the combination matrix and decision.
- Before implementing a wave, read `docs/design/NN-*.md` and `docs/design/tests/onda-N-*.md`; task IDs (`T-F-07`) and scenario IDs (`S-1`, `CT-01`) cited in commits and tests come from those docs.

## Commands

```bash
uv sync                                   # installs dependencies (includes dev group: pytest, httpx, ruff, mypy, import-linter, pip-audit)
./scripts/ci/all.sh                       # runs all local validations (hygiene, quality, security, tests)
./scripts/ci/all.sh --container           # includes container tests (requires Docker)
./scripts/ci/tests.sh unit                # runs a specific layer (static, unit, integration, api, all)
uv run pytest tests/test_foundation.py::test_config_gemini_without_key_fails   # single test
scripts/container-tests.sh [CT-01 CT-02] # image/Compose tests (requires Docker; CT-01 and CT-02 active)
uv run python scripts/evaluator.py --until 1 # validates step 1 with API in container (--mode local for uv run)

# Spike (requires a real model; Gemini requires GOOGLE_API_KEY in .env)
uv run python -m spike.run_real --provider gemini --repetitions 3
uv run python -m spike.matrix --gemini --repetitions 3
```

Linter/formatter (`ruff`), type checking (`mypy`), architecture contracts (`import-linter`), and security auditing (`pip-audit`) run via `scripts/ci/` (the same scripts used by GitHub Actions). Outside the Dev Container, use `./scripts/devcontainer-shell.sh ...`.

## Architecture and Pitfalls Spanning Multiple Files

- **Config (`infrastructure/config.py`)**: `load_config()` calls `load_dotenv` and treats an **empty variable as unset** (`.env` copied from `.env.example` has all keys empty). `LLM_PROVIDER=gemini` requires `GOOGLE_API_KEY`; `ollama` does not. In Compose, `environment:` overrides empty values from `.env` (database paths in `/app/var`, `AURORA_HOST=0.0.0.0`).
- **Model (`infrastructure/llm/factory.py`)**: `create_model(cfg)` returns `Gemini` (with `HttpRetryOptions`) or `LiteLlm("ollama_chat/<modelo>")`. Ollama (`qwen3.8`) returns `Part(thought=True)` alongside the response: the final API must filter `p.text and not p.thought`.
- **Spike decisions that Waves 2–4 code must follow** (details in `docs/design/spike/resultados.md`):
  - Confirmation via `FunctionTool(func, require_confirmation=...)`; the tool body only executes after approval.
  - Mixed topology **without** `disallow_transfer_to_parent/peers` (`False`) and `resumability_config=None`. With transfer blocks active, the `Runner` falls back to the root agent on resume and confirmation fails **silently** (`200` without executing anything).
  - Dependencies: `sqlalchemy[asyncio]` + `aiosqlite` + `greenlet` for `DatabaseSessionService` on SQLite.
  - In API tests, do not assert the model's exact text (it varies across runs); assert state (reservations, events, HTTP status).
- **Container**: multi-stage `Dockerfile`, user uid 1000, read-only `/app/dados`, `/app/var` on named volume `aurora-var`; healthcheck at `/saude`; port published only on `127.0.0.1:8000`; `stop_grace_period: 60s`.
