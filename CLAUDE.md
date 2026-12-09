# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

`AGENTS.md` é a fonte de verdade para regras invioláveis (nunca alterar `dados/`, G1–G5 em código), stack, ondas e estrutura alvo. Não duplique esse conteúdo aqui.

## Fluxo obrigatório de desenvolvimento (Claude e agentes)

- **Worktrees:** use sempre uma `git worktree` dedicada (com branch própria) criada dentro de `.worktrees/<nome>` na raiz do projeto, seguindo a skill `git-worktrees` (`.agents/skills/git-worktrees/SKILL.md`). Scripts, buscas e testes na raiz devem sempre ignorar `.worktrees/`.
- **Testes e validações locais com subagentes:** antes de enviar o código para revisão ou abrir PR, execute as validações localmente via `./scripts/ci/all.sh` (ou os scripts por camada em `scripts/ci/`) usando subagentes dedicados.
- **Code review com subagente:** após as validações locais passarem, rode um code review com subagente independente antes de encerrar ou avançar.

## Estado atual (verifique com `git log` antes de assumir)

- **Onda 0 concluída** (fundação + spike da confirmação, Go em `google-adk[db]==2.2.0`; imagem Docker, Compose, skill `git-worktrees` e CI modular com `scripts/ci/`).
- **Onda 1 concluída** (Clean Architecture em `domain/`, `application/`, `infrastructure/` e `interfaces/`; SQLAlchemy 2.0 + Alembic com WAL e índice único parcial `ux_reserva_ativa`; `DatabaseSessionService` em SQLite WAL; parser e busca BM25 do regulamento; rotas de verificação `/saude`, `/apartamentos/{n}/reservas` e `/apartamentos/{n}/visitantes`; `aurora-api`, `aurora-restaurar`, `scripts/avaliador.py --ate 1` e `CT-01`/`CT-02` operacionais).
- **Onda 2 concluída** (casos de uso e tools ADK em `infrastructure/adk/tools/` com G1, G2, G4 e G5; dublê `tests/fake_model.py` e fixtures em `tests/fixtures/eventos/`).
- **Próximo passo:** Onda 3 (agentes, `App` e `Runner`). `spike/` é código descartável de validação do ADK (não faz parte do pacote `aurora`); `docs/design/spike/resultados.md` registra a matriz de combinações e a decisão.
- Antes de implementar uma onda, leia `docs/design/NN-*.md` e `docs/design/tests/onda-N-*.md`; IDs de tarefa (`T-F-07`) e de cenário (`S-1`, `CT-01`) citados em commits e testes vêm desses docs.

## Comandos

```bash
uv sync                                   # instala (inclui grupo dev: pytest, httpx, ruff, mypy, import-linter, pip-audit)
./scripts/ci/all.sh                       # roda todas as validações locais (hygiene, quality, security, tests)
./scripts/ci/all.sh --container           # inclui testes de container (exige Docker)
./scripts/ci/tests.sh unit                # roda uma camada específica (estatico, unit, integracao, api, all)
uv run pytest tests/test_fundacao.py::test_config_gemini_sem_chave_falha   # um teste
scripts/testes-container.sh [CT-01 CT-02] # testes da imagem/Compose (exige Docker; CT-01 e CT-02 ativos)
uv run python scripts/avaliador.py --ate 1 # valida passo 1 com API no container (--modo local para uv run)

# Spike (precisa de modelo real; Gemini exige GOOGLE_API_KEY no .env)
uv run python -m spike.rodar_real --provider gemini --repeticoes 3
uv run python -m spike.matriz --gemini --repeticoes 3
```

Linter/formatter (`ruff`), tipagem (`mypy`), contratos de arquitetura (`import-linter`) e auditoria (`pip-audit`) são executados via `scripts/ci/` (mesmos scripts usados pelo GitHub Actions). Fora do Dev Container use `./scripts/devcontainer-shell.sh ...`.

## Arquitetura e armadilhas que exigem ler vários arquivos

- **Config (`config.py`)**: `carregar_config()` faz `load_dotenv` e trata variável **vazia como ausente** (o `.env` copiado de `.env.example` tem todas as chaves vazias). `LLM_PROVIDER=gemini` exige `GOOGLE_API_KEY`; `ollama` não. No Compose, `environment:` sobrepõe valores vazios do `.env` (caminhos de banco em `/app/var`, `AURORA_HOST=0.0.0.0`).
- **Modelo (`modelo.py`)**: `criar_modelo(cfg)` devolve `Gemini` (com `HttpRetryOptions`) ou `LiteLlm("ollama_chat/<modelo>")`. Ollama (`qwen3.8`) devolve `Part(thought=True)` junto da resposta: a API final deve filtrar `p.text and not p.thought`.
- **Decisões do spike que o código das Ondas 2–4 deve seguir** (detalhes em `docs/design/spike/resultados.md`):
  - Confirmação via `FunctionTool(func, require_confirmation=...)`; o corpo da tool só roda após aprovação.
  - Topologia mista **sem** `disallow_transfer_to_parent/peers` (`False`) e `resumability_config=None`. Com bloqueios ativos, o `Runner` volta ao agente principal na retomada e a confirmação falha **silenciosamente** (`200` sem executar nada).
  - Dependências: `sqlalchemy[asyncio]` + `aiosqlite` + `greenlet` para o `DatabaseSessionService` em SQLite.
  - Nos testes de API não assertar o texto do modelo (varia entre rodadas); assertar estado (reservas, eventos, status HTTP).
- **Container**: `Dockerfile` multi-stage, usuário uid 1000, `/app/dados` somente leitura, `/app/var` volume nomeado `aurora-var`; healthcheck em `/saude`; porta publicada só em `127.0.0.1:8000`; `stop_grace_period: 60s`.
