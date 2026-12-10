# AGENTS.md — Instruções para Agentes

Este repositório contém o projeto **Residencial Aurora** (Desafio de Criação de Agentes com Google ADK): um assistente virtual multiagente exposto via API HTTP em `http://localhost:8000`, onde o modelo conduz a conversa, mas todas as regras críticas do condomínio são garantidas em código.

> **Filosofia do projeto:** o modelo decide o caminho, o código decide o que é permitido.

---

## 1. Regras invioláveis

1. **Nunca altere `dados/`**: os arquivos em `dados/` (`apartamentos.json`, `areas.json`, `reservas.json`, `visitantes.json`, `regulamento.md`) são somente leitura e representam o estado inicial exigido pelo avaliador.
2. **Nunca versione segredos, bancos locais nem worktrees**: `.env`, `var/` e `.worktrees/` ficam fora do Git **e fora da imagem Docker** (`.dockerignore`; chave só em tempo de execução, nunca em `ARG`/`ENV`). Versione apenas `.env.example` (somente nomes das variáveis, sem valores).
3. **Stack obrigatória**:
   - Python **3.12+** gerenciado com **`uv`** (`pyproject.toml` e `uv.lock` versionados).
   - **`google-adk`** na série 2, `>= 2.2.0`, com **versão exata fixada** (`==2.x.y`).
   - Modelos Gemini via Google AI Studio (com suporte opcional a Ollama via `LiteLlm` controlado por `.env`).
   - **Execução em containers**: imagem Docker única (`Dockerfile` na raiz) e `compose.yaml` como caminho oficial para subir a API localmente; Kubernetes é o alvo futuro, com a mesma imagem. Por isso a imagem segue o modelo doze-fatores (config por ambiente, estado só em `/app/var` no volume, log em `stdout`, parada limpa por `SIGTERM`) e roda **uma réplica, um processo** enquanto o banco for SQLite e as travas por sessão forem em memória.
4. **As 5 garantias devem estar em código (nunca apenas em prompt)**:
   - **G1 (Confirmação):** ações com cobrança (`taxa > 0`) ou liberação de acesso (visitantes) ficam pendentes até resposta em `POST /sessoes/{session_id}/confirmacoes`. Reenvio ou `id` inexistente retorna `409`. Ações sem cobrança/acesso (ex.: quadra com taxa `0`, cancelamento) não pedem confirmação.
   - **G2 (Isolamento por apartamento):** o apartamento é fixado na criação da sessão (`POST /sessoes`) e lido pelas tools exclusivamente do `state` da sessão. Nenhuma tool pode aceitar um apartamento escolhido pelo modelo sem validar contra a sessão, nem vazar dados de outros apartamentos na resposta ou nos eventos.
   - **G3 (Persistência no reinício):** dados do condomínio (`var/condominium.db`) e sessões ADK (`var/sessions.db`) persistem em SQLite com `WAL` e `busy_timeout` (no container, em `/app/var` num volume nomeado; nunca bind mount nem volume de rede). Reiniciar a API mantém sessões, eventos, reservas e visitantes. `aurora-restaurar` restaura reservas/visitantes a partir de `dados/`, preserva sessões e nunca reutiliza códigos de reserva já emitidos.
   - **G4 (Regulamento consultado, não carregado):** o agente principal não recebe o regulamento nas instruções; dúvidas são respondidas consultando apenas trechos relevantes de `dados/regulamento.md`, sem poluir eventos da sessão com capítulos de outros assuntos.
   - **G5 (Exclusividade sob concorrência):** no máximo uma reserva ativa (`status = 'active'`) por `(area, date)`, garantida no momento da gravação (índice único parcial `WHERE status = 'active'` + transação `BEGIN IMMEDIATE`). Em disputa simultânea, ambas as requisições retornam `200`, uma vence e a outra é recusada normalmente.

---

## 2. Ambiente e execução

O projeto possui Dev Container em `.devcontainer/` (Python 3.12, `uv`, `sqlite3`, `jq`, portas `8000` e `8001`, e `host.docker.internal` para Ollama no host). O Dev Container é o **ambiente de desenvolvimento**; a **imagem de execução** da API é outra, definida pelo `Dockerfile` da raiz e subida pelo `compose.yaml`.

```bash
# Subir o Dev Container (constrói a imagem e roda `uv sync` quando houver `pyproject.toml`)
./scripts/devcontainer-up.sh

# Abrir shell no container ou rodar um comando diretamente
./scripts/devcontainer-shell.sh
./scripts/devcontainer-shell.sh uv run aurora-api

# Parar e remover o container
./scripts/devcontainer-down.sh

# Agentes de código dentro do Dev Container (Claude Code e Antigravity CLI)
./scripts/devcontainer-claude.sh [args]   # roda `claude --dangerously-skip-permissions` (YOLO) no container
./scripts/devcontainer-agy.sh [args]      # roda `agy --dangerously-skip-permissions` (YOLO) no container
./scripts/devcontainer-sync-agents.sh [--credentials]  # espelha config/skills/login/git do host
```

`claude` e `agy` vêm instalados na imagem do Dev Container. Os scripts rodam os agentes em modo YOLO e sincronizam do host skills, `settings.json` (sem hooks), conta/login do Claude (Keychain), identidade do Git e as sessões do Claude deste projeto (bind mount); detalhes em `.devcontainer/README.md`. O `agy` ainda pede login no primeiro uso (`/login` no `claude` só se a cópia do Keychain falhar). O login fica nos volumes nomeados `aurora-dev-claude` (`~/.claude`) e `aurora-dev-agy` (`~/.gemini`), então sobrevive a `devcontainer-up.sh --rebuild` e `devcontainer-down.sh`. Nenhuma credencial entra na imagem nem no repositório. Para apagar os logins: `docker volume rm aurora-dev-claude aurora-dev-agy`.

Comandos previstos do pacote `aurora` (após Onda 0/1):

```bash
uv sync

# Caminho oficial: API em container (Docker Compose)
docker compose run --rm api aurora-restaurar   # restaura reservas e visitantes no volume
docker compose up                              # sobe a API em http://localhost:8000 (Ctrl+C para)
docker compose down -v                         # para e apaga o volume dos bancos

# Desenvolvimento sem container
uv run aurora-restaurar   # restaura reservas e visitantes para o estado de dados/
uv run aurora-api         # sobe a API em http://localhost:8000
```

Não rode os dois modos apontando para os mesmos bancos: o container usa o volume `aurora-var`, o `uv run` usa `var/` local.

---

## 3. Documentação de referência e ordem de trabalho

Antes de implementar qualquer tarefa, consulte a documentação de design:

- **Enunciado e contrato da API:** `README.md`
- **Índice de design e ondas de construção:** `docs/design/README.md`
- **High Level Design (HLD):** `docs/design/hld.md`
- **Feature Design Docs (FDDs críticos — G2, G5, G1, API):** `docs/design/fdd/README.md`
- **Plano do spike (Onda 0):** `docs/design/spike/README.md`
- **Estratégia e testes por onda:** `docs/design/tests/testes.md`

### Ondas de execução

| Onda | Foco | Docs principais |
| --- | --- | --- |
| **0 — Fundação e risco** | Setup `uv`, `.env`, `infrastructure/config.py`, `infrastructure/llm/factory.py` e spike de confirmação com SQLite + reinício | `00-fundacao.md`, `01-spike-confirmacao.md` |
| **1 — Dados e conhecimento** | Esquema SQLite + WAL + índice único, restauração, índice/busca do regulamento, rotas de verificação | `02-g3-persistencia.md`, `03-g5-exclusividade.md`, `04-g4-regulamento.md`, `08-r7-api.md` |
| **2 — Tools com garantias** | Tools de reservas, visitantes e regulamento com G1, G2 e G5 embutidos | `05-g2-sessao-apartamento.md`, `06-g1-confirmacao.md`, `03`, `04` |
| **3 — Agentes e runtime** | Agente principal + especialistas, `App` e `Runner` | `07-r1-agentes.md` |
| **4 — API de conversa** | Rotas de sessão, mensagens, confirmações e eventos; reinício e concorrência | `08-r7-api.md`, `06`, `02`, `03` |
| **5 — Validação e entrega** | Script dos 15 passos do avaliador, checagens estáticas e `README.md` final | `09-validacao-readme.md` |

### Estrutura alvo do código (Clean Architecture)

Regra de dependência: `interfaces/` e `infrastructure/` dependem de `application/` e `domain/`; `application/` depende apenas de `domain/`; `domain/` não importa nenhum framework (sem FastAPI, SQLAlchemy, Alembic ou ADK).

```text
src/aurora/
  domain/                      # Camada de domínio (Python puro, sem frameworks)
    entities.py                # Entidades/VOs imutáveis (Apartment, Area, Reservation, Visitor, Regulation*, ...)
    ports.py                   # Contratos internos (typing.Protocol): CondominiumRepository, RegulationRepository, SeedDataSource
    exceptions.py              # Exceções de domínio
  application/                 # Casos de uso (depende apenas de domain/)
    use_cases/
      restore_data.py          # Restauração/inicialização do condomínio a partir de SeedDataSource
      verification.py          # ListApartmentReservations, ListApartmentVisitors
      regulation.py            # SearchRegulation
      reservations.py          # (Onda 2) CheckAvailability, ReserveArea, CancelReservation, ListMyReservations
      visitors.py              # (Onda 2) AuthorizeVisitor, ListMyVisitors
      conversations.py         # (Onda 4) CreateSession, SendMessage, RespondConfirmation, GetEvents
  infrastructure/              # Adaptadores concretos (implementam domain/ports.py)
    config.py                  # Variáveis de ambiente e validação na subida
    llm/
      factory.py               # Fábrica do modelo (Gemini | Ollama LiteLlm)
    persistence/
      connection.py            # SQLAlchemy 2.0 Engine, pragmas WAL/busy_timeout/FK e BEGIN IMMEDIATE
      models.py                # Modelos SQLAlchemy ORM + índice único parcial ux_active_reservation
      migrations/              # Alembic (env.py, versions/, runner programático)
      repository.py            # SqlAlchemyCondominiumRepository
      seed_loader.py           # JsonSeedDataSource (lê dados/*.json somente leitura)
    regulation/
      markdown_parser.py       # Parser de dados/regulamento.md (14 capítulos, 96 artigos)
      bm25_search.py           # Bm25RegulationRepository (busca determinística em 2 etapas)
    adk/
      session_service.py       # DatabaseSessionService com SQLite WAL + timeout
      tools/                   # (Onda 2) context.py, reservations.py, visitors.py, regulation.py
      agents/                  # (Onda 3) root.py, reservations.py, visitors.py, regulation.py
      runtime.py               # (Onda 3) App e Runner do ADK
  interfaces/                  # Adaptadores de entrada (HTTP e CLI) + composition root
    http/
      schemas.py               # DTOs Pydantic v2 (campos em EN, aliases JSON em PT-BR do avaliador)
      routes.py                # Rotas FastAPI (/saude, /apartamentos/..., /sessoes/...)
      confirmations.py         # (Onda 4) Tradutor de pendências/respostas de confirmação ADK
      app.py                   # create_app() e lifespan (injeção de dependências)
    cli.py                     # Entrypoints aurora-api e aurora-restaurar
  cli.py                       # Re-export para pyproject.toml (aurora-api, aurora-restaurar)
scripts/
  ci/                          # Scripts de validação por camada (usados localmente e no CI)
    all.sh                     # Orquestrador local (hygiene + quality + security + tests [--container])
    hygiene.sh                 # Lockfile, C-01..C-03, C-11
    quality.sh                 # Ruff, Mypy, Import Linter e cobertura de markers
    security.sh                # pip-audit (+ gitleaks/trivy locais quando disponíveis)
    tests.sh                   # Execução de pytest por camada (static, unit, integration, api, all)
  devcontainer-*.sh            # Scripts do Dev Container
  evaluator.py                 # Validação dos 15 passos (--mode docker | --mode local)
  container-tests.sh          # Testes CT da imagem e do Compose
Dockerfile                     # Imagem de execução da API (multi-stage, usuário não root)
compose.yaml                   # Serviço api, volume aurora-var, porta 127.0.0.1:8000
.dockerignore                  # .env, var/, .worktrees/ e o que não vai para a imagem
.agents/skills/                # Skills do projeto para agentes (ex.: git-worktrees)
.worktrees/                    # Git worktrees locais de desenvolvimento (fora do Git/Docker)
deploy/k8s/                    # Manifests do Kubernetes (futuro)
var/                           # Bancos SQLite do modo uv run (fora do Git)
```

---

## 4. Convenções para agentes

- **Leia antes de codar:** confira o design doc e o guia de testes da onda correspondente antes de propor ou editar código.
- **Ignore `docs/v2/` na v1:** não leia nem consulte arquivos em `docs/v2/` durante o desenvolvimento da v1; essa pasta guarda apenas pendências e planejamento para a v2/produção, fora do escopo atual.
- **Respeite os portões de onda:** não avance para uma onda dependente sem validar o critério de pronto da onda atual (em especial o spike da Onda 0).
- **Itens `[spike]`:** tudo marcado com `[spike]` nos design docs é hipótese até ser validado empiricamente na versão fixada do ADK; ao confirmar, atualize o respectivo doc.
- **Testes e validação local com subagentes (obrigatório antes de revisão/PR):** antes de enviar código para code review ou abrir PR, execute as validações localmente via `scripts/ci/` (`./scripts/ci/all.sh` ou por camada: `hygiene.sh`, `quality.sh`, `security.sh`, `tests.sh`) usando subagentes dedicados (preferencialmente via `uv run` dentro do Dev Container ou ambiente Python 3.12+).
- **Code review obrigatório com subagente:** ao concluir qualquer desenvolvimento ou onda — sempre após as validações locais passarem —, execute uma revisão de código (code review) com subagente independente antes de finalizar ou avançar para a próxima etapa.
- **Uso de Git worktrees:** use sempre `git worktree` dedicada (com branch própria) durante o desenvolvimento de cada onda ou entrega, mantendo a branch base limpa. Toda worktree **deve ser criada em `.worktrees/<nome>` dentro do projeto** (siga a skill `git-worktrees` em `.agents/skills/git-worktrees/SKILL.md`). A pasta corrente, o `pytest`, o build Docker e qualquer script/checagem executada na raiz devem ignorar `.worktrees/`.
- **Idioma:**
  - **Comunicação e documentação:** em português (PT-BR).
  - **Código, ferramentas, skills e contratos internos:** sempre em inglês (EN) padrão — módulos, arquivos, classes, funções, tools, skills (`.agents/skills/`), contratos internos, variáveis, tipos, testes, comentários, docstrings e logs internos. Vale também para o **banco**: tabelas, colunas, índices, constraints e valores gravados (como `status`).
  - **Contrato externo do avaliador:** manter em português (PT-BR) apenas o que é exigido literalmente pelo enunciado/avaliador (rotas HTTP, chaves JSON serializadas da API via aliases/campos, arquivos somente leitura em `dados/` (a tradução para os nomes internos é feita em `seed_loader.py`), comandos CLI previstos e interações/prompts voltados ao morador).
