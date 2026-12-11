# Residencial Aurora — Assistente Virtual de Condomínio

Assistente virtual multiagente construído com **Google ADK (`2.2.0`)** e **FastAPI**, exposto em `http://localhost:8000`, para atendimento de moradores do Residencial Aurora (reservas de áreas comuns, autorização de visitantes e dúvidas sobre o regulamento interno).

> **Princípio de desenho:** o modelo conduz a conversa, mas todas as regras críticas do condomínio são impostas em código — nenhuma mensagem do morador consegue furá-las.

- **Guia completo de instalação e operação:** [docs/instalacao-e-execucao.md](docs/instalacao-e-execucao.md)
- **Painel de testes manuais e execução de evaluation:** [docs/painel-testes-e-evaluation.md](docs/painel-testes-e-evaluation.md)
- **Design docs, FDDs e estratégia de testes:** [docs/design/README.md](docs/design/README.md)
- **Enunciado original do desafio (README anterior):** [docs/enunciado-original.md](docs/enunciado-original.md)

---

## Arquitetura

### Agentes e topologia (Google ADK)

| Agente | Papel | Como é acionado | Por quê |
| --- | --- | --- | --- |
| `aurora` (principal) | Recepção, triagem e resposta final | Entrada do `Runner` | Não possui tools de escrita nem o texto do regulamento; decide apenas qual especialista acionar. |
| `reservations` | Listar áreas, checar disponibilidade, reservar, cancelar e listar reservas do morador | `sub_agent` (transferência) | Fluxo de reservas tem confirmação humana (`G1`) e múltiplas interações de estado. |
| `visitors` | Autorizar entrada e listar visitantes do morador | `sub_agent` (transferência) | Fluxo de autorização exige confirmação humana (`G1`) antes de gravar acesso. |
| `regulation` | Responder dúvidas sobre o regulamento interno consultando trechos via BM25 | `AgentTool` | Consulta sem efeito colateral; isola a busca em sessão própria para não poluir o histórico com capítulos irrelevantes (`G4`). |

```mermaid
flowchart LR
    Client["Cliente HTTP<br/>localhost:8000"] --> API["FastAPI<br/>interfaces/http/"]
    API --> UC["Casos de Uso<br/>application/use_cases/"]
    UC --> GW["AdkConversationGateway<br/>infrastructure/adk/"]
    GW --> Root["Agente Principal<br/>aurora"]
    Root -- "sub_agent" --> Res["reservations"]
    Root -- "sub_agent" --> Vis["visitors"]
    Root -- "AgentTool" --> Reg["regulation"]
    Res --> DB[("SQLite WAL<br/>condominium.db")]
    Vis --> DB
    Reg --> BM25["Busca BM25<br/>dados/regulamento.md"]
    GW --> Sess[("SQLite WAL<br/>sessions.db")]
```

### Armazenamento, sessão e camadas

- **Dois bancos SQLite em modo `WAL` com `busy_timeout = 5000 ms`:**
  - `condominium.db` (SQLAlchemy 2.0 + Alembic): apartamentos, áreas, reservas, códigos emitidos e visitantes.
  - `sessions.db` (`DatabaseSessionService` do ADK): sessões, estado (`state["apartment"]`) e histórico de eventos.
  - No container, ambos vivem em `/app/var/` sobre o volume nomeado `aurora-var` (nunca bind mount nem volume de rede).
- **Arquitetura em camadas (Clean Architecture):**
  - `src/aurora/domain/`: entidades, contratos (`Protocol`), exceções e validadores puros (zero frameworks).
  - `src/aurora/application/`: casos de uso (reservas, visitantes, regulamento, verificação, restauração e conversa).
  - `src/aurora/infrastructure/`: adaptadores concretos (configuração, i18n, fábrica de modelos Gemini/Ollama, persistência SQLite/Alembic, busca BM25 e runtime/tools/agentes ADK).
  - `src/aurora/interfaces/`: rotas HTTP FastAPI, schemas Pydantic v2 (com aliases PT-BR para o contrato da API) e CLIs (`aurora-api`, `aurora-restaurar`).
- **Topologia de processo:** uma réplica, um único processo (`uvicorn` com 1 worker), enquanto o estado residir em SQLite e os locks por sessão em memória.

---

## Garantias

Todas as cinco garantias do desafio são aplicadas em código (nunca apenas em prompt) e verificadas por testes estáticos, unitários, de integração e E2E.

| Garantia | Onde no código | Por que não depende do modelo |
| --- | --- | --- |
| **G1 — Confirmação obrigatória** | `src/aurora/infrastructure/adk/tools/reservations/reserve_area_tool.py:build_reserve_area_tool`, `src/aurora/infrastructure/adk/tools/visitors/authorize_visitor_tool.py:build_authorize_visitor_tool`, `src/aurora/infrastructure/adk/confirmations/response_builder.py:build_confirmation_response`, `src/aurora/infrastructure/adk/confirmations/state.py:pending_confirmations`, `src/aurora/interfaces/http/routes/conversations.py:respond_confirmation` | Ações com `taxa > 0` ou autorização de visitante usam `require_confirmation` no `FunctionTool`. Só a rota `POST /sessoes/{id}/confirmacoes` chama `build_confirmation_response`, depois de validar que o `id` está pendente; reenvio ou `id` inexistente retorna `409`. |
| **G2 — Isolamento por apartamento** | `src/aurora/infrastructure/adk/tools/session_context.py:get_session_apartment`, `src/aurora/infrastructure/adk/conversation_gateway.py:AdkConversationGateway.create_session` | Nenhuma tool aceita parâmetro de apartamento (validado em teste estático `C-04`). O apartamento é gravado uma única vez no `state` na criação da sessão e lido exclusivamente via `get_session_apartment(tool_context)`. |
| **G3 — Persistência no reinício** | `src/aurora/infrastructure/adk/session_service.py:create_session_service`, `src/aurora/infrastructure/persistence/connection.py:create_sqlite_engine`, `src/aurora/application/use_cases/restore_data/restore_condominium_data.py:RestoreCondominiumData`, `src/aurora/infrastructure/persistence/reservation_code_issuer.py:ReservationCodeIssuer` | Sessões (`DatabaseSessionService`) e dados do condomínio ficam em SQLite WAL persistido em volume. Reiniciar a API aplica migrações sem recarregar `dados/`. `aurora-restaurar` restaura reservas/visitantes mantendo sessões e sem reutilizar códigos já emitidos. |
| **G4 — Regulamento consultado, não carregado** | `src/aurora/infrastructure/regulation/bm25_search.py:Bm25RegulationRepository`, `src/aurora/infrastructure/adk/agents/root.py:build_root_agent`, `src/aurora/infrastructure/adk/agents/regulation.py:build_regulation_agent` | O agente principal não recebe o texto do regulamento (`C-07`). A busca BM25 em 2 estágios escolhe no máximo 1 capítulo e até 2 artigos daquele capítulo, evitando vazamento de outros capítulos nos eventos. |
| **G5 — Exclusividade sob concorrência** | `src/aurora/infrastructure/persistence/models/reservation_model.py:ReservationModel`, `src/aurora/infrastructure/persistence/repositories/reservation_store.py:ReservationStore.create_reservation`, `src/aurora/infrastructure/persistence/connection.py:session_scope` | Índice único parcial `ux_active_reservation` em `(area, date) WHERE status = 'active'` combinado com transação `BEGIN IMMEDIATE` (`session_scope(engine, immediate=True)`). Sob disputa simultânea, uma gravação vence e a outra recebe `Unavailable` sem erro 500. |

### Como cada garantia opera em código

- **G1 (Confirmação):** `reserve_area` usa predicado dinâmico (`_needs_reservation_confirmation`) que exige confirmação apenas quando `taxa > 0` (quadra com taxa `0` e cancelamento executam direto). `authorize_visitor` exige confirmação sempre. Mesmo que o morador escreva *"já estou confirmando"*, o ADK pausa a chamada e devolve a pendência na API; o único construtor de `FunctionResponse` para `adk_request_confirmation` é `build_confirmation_response` (verificado por `C-10`).
- **G2 (Apartamento da sessão):** `AdkConversationGateway.create_session` valida o apartamento e inicializa `state["apartment"]`. Todas as tools de reservas e visitantes obtêm o apartamento via `get_session_apartment`, sem nunca expor parâmetro de apartamento ao modelo nem usar `output_key` (`C-04`, `C-05`).
- **G3 (Persistência):** `create_sqlite_engine` e `create_session_service` configuram `PRAGMA journal_mode = WAL` e `busy_timeout = 5000`. A subida da API executa migrações Alembic e carrega o seed somente quando o banco está vazio; reinícios preservam tudo. `RestoreCondominiumData` limpa e recarrega reservas/visitantes preservando `issued_codes` e `sessions.db`.
- **G4 (Regulamento):** `Bm25RegulationRepository` indexa os 14 capítulos e 96 artigos de `dados/regulamento.md`. No estágio 1 seleciona o capítulo mais relevante (ou nenhum, abaixo do limiar); no estágio 2 retorna no máximo 2 artigos daquele capítulo. O especialista `regulation` roda via `AgentTool`, mantendo o contexto principal limpo.
- **G5 (Exclusividade):** `ReservationStore.create_reservation` abre `session_scope(engine, immediate=True)`, serializando escritas no SQLite com `BEGIN IMMEDIATE`. Se outra transação já gravou uma reserva ativa para `(area, date)`, o índice parcial `ux_active_reservation` bloqueia a duplicata e o store converte o `IntegrityError` em `Unavailable`.

---

## Como rodar

### Pré-requisitos

- **Docker** com **Docker Compose v2** (`docker compose`) — caminho oficial de execução.
- **Python 3.12+** e **`uv`** — para desenvolvimento local, testes e script do avaliador.
- **Chave do Google AI Studio** (`GOOGLE_API_KEY`) para o provedor padrão (`gemini`).

### 1. Configurar o `.env`

```bash
cp .env.example .env
```

Preencha `GOOGLE_API_KEY` no `.env` (variáveis vazias assumem os valores padrão):

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `LLM_PROVIDER` | `gemini` | Provedor de modelo (`gemini` ou `ollama`). |
| `GOOGLE_API_KEY` | *(obrigatória no `gemini`)* | Chave do Google AI Studio. |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite-preview` | Modelo Gemini usado pelos agentes. |
| `OLLAMA_MODEL` | `qwen3.8:27b-mlx` | Modelo usado quando `LLM_PROVIDER=ollama`. |
| `OLLAMA_API_BASE` | `http://localhost:11434` (`http://host.docker.internal:11434` no container) | Endpoint do servidor Ollama. |
| `AURORA_API_PORT` | `8000` | Porta no host mapeada pelo Docker Compose (`127.0.0.1:<porta>:8000`). |
| `AURORA_LOCALE` | `pt-BR` | Idioma das mensagens ao morador. |

### 2. Subir com Docker Compose (caminho oficial)

```bash
# Restaurar reservas e visitantes iniciais no volume aurora-var
docker compose run --rm api aurora-restaurar

# Subir a API em http://localhost:8000 (Ctrl+C para parar)
docker compose up --build
```

Ao parar com `Ctrl+C` e executar `docker compose up` novamente, sessões, eventos, reservas e visitantes são preservados no volume `aurora-var`. Para zerar completamente o volume: `docker compose down -v`.

### 3. Alternativa local sem container (`uv run`)

> Não execute o container e o modo `uv run` simultaneamente na porta `8000`. O container usa o volume `aurora-var`; o modo local usa `./var/`.

```bash
uv sync
uv run aurora-restaurar
uv run aurora-api
```

### 4. Uso opcional com Ollama

Com o servidor Ollama rodando no host (`11434`), configure no `.env`:

```env
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen3.8:27b-mlx
```

No Docker Compose, o serviço `api` já aponta `OLLAMA_API_BASE` para `http://host.docker.internal:11434`.

### 5. Testes e script do avaliador (15 passos)

```bash
# Suíte automatizada (estáticos, unitários, integração e API)
uv run pytest

# Validação completa de CI local (hygiene, ruff, mypy, import-linter, pip-audit e pytest)
./scripts/ci/all.sh

# Testes de imagem e container (CT-01 a CT-04)
./scripts/container-tests.sh

# Script do avaliador — 15 passos completos (padrão: Docker Compose)
uv run python scripts/evaluator.py

# Variação com redações alternativas das mensagens
uv run python scripts/evaluator.py --variante

# Execução dos 15 passos no modo local (sem container)
uv run python scripts/evaluator.py --mode local
```

### 6. Painel Web — Relatórios do Avaliador e Chat Manual

O repositório inclui um painel web unificado ([`scripts/evaluator_viewer.html`](scripts/evaluator_viewer.html)) servido por [`scripts/chat_tester_server.py`](scripts/chat_tester_server.py) com proxy local `/api/*`, reunindo duas abas na mesma interface:

- **📊 Relatórios**: visualiza e compara os relatórios JSON gerados pelo `scripts/evaluator.py` em `var/evaluator-reports/` (passos 1–15, métricas de latência, garantias G1–G5 e interações).
- **💬 Chat Manual**: playground interativo para conversar com o assistente pela API HTTP (`POST /sessoes`, `/mensagens`, `/confirmacoes`), aprovar/recusar confirmações pendentes (**G1**), testar reenvio `409`, alternar entre apartamentos (**G2**), anexar `session_id` existente (**G3**) e inspecionar estado do apartamento, eventos ADK (**G4**) e logs HTTP em tempo real.

```bash
# Via Docker Compose (sobe a API + o painel com profile "panel")
docker compose --profile panel up

# Ou localmente (com a API já rodando em http://127.0.0.1:8000)
python3 scripts/chat_tester_server.py
```

Acesse `http://127.0.0.1:8001` (ou `http://127.0.0.1:8001/#chat` para abrir direto no Chat Manual). A porta no host pode ser ajustada via `AURORA_PANEL_PORT`. Guia completo de uso do painel e das opções de evaluation em [docs/painel-testes-e-evaluation.md](docs/painel-testes-e-evaluation.md).

### Alvo futuro: Kubernetes

A imagem segue o modelo twelve-factor (configuração por variáveis de ambiente, estado isolado em `/app/var`, logs em `stdout`, encerramento gracioso em `SIGTERM`), permitindo implantação futura em Kubernetes com **1 réplica** e um **PersistentVolumeClaim (PVC)** enquanto o armazenamento for SQLite. Detalhes em [docs/design/hld.md](docs/design/hld.md).
