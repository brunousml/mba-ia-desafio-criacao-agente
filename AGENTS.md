# AGENTS.md — Instruções para Agentes

Este repositório contém o projeto **Residencial Aurora** (Desafio de Criação de Agentes com Google ADK): um assistente virtual multiagente exposto via API HTTP em `http://localhost:8000`, onde o modelo conduz a conversa, mas todas as regras críticas do condomínio são garantidas em código.

> **Filosofia do projeto:** o modelo decide o caminho, o código decide o que é permitido.

---

## 1. Regras invioláveis

1. **Nunca altere `dados/`**: os arquivos em `dados/` (`apartamentos.json`, `areas.json`, `reservas.json`, `visitantes.json`, `regulamento.md`) são somente leitura e representam o estado inicial exigido pelo avaliador.
2. **Nunca versione segredos nem bancos locais**: `.env` e `var/` ficam fora do Git **e fora da imagem Docker** (`.dockerignore`; chave só em tempo de execução, nunca em `ARG`/`ENV`). Versione apenas `.env.example` (somente nomes das variáveis, sem valores).
3. **Stack obrigatória**:
   - Python **3.12+** gerenciado com **`uv`** (`pyproject.toml` e `uv.lock` versionados).
   - **`google-adk`** na série 2, `>= 2.2.0`, com **versão exata fixada** (`==2.x.y`).
   - Modelos Gemini via Google AI Studio (com suporte opcional a Ollama via `LiteLlm` controlado por `.env`).
   - **Execução em containers**: imagem Docker única (`Dockerfile` na raiz) e `compose.yaml` como caminho oficial para subir a API localmente; Kubernetes é o alvo futuro, com a mesma imagem. Por isso a imagem segue o modelo doze-fatores (config por ambiente, estado só em `/app/var` no volume, log em `stdout`, parada limpa por `SIGTERM`) e roda **uma réplica, um processo** enquanto o banco for SQLite e as travas por sessão forem em memória.
4. **As 5 garantias devem estar em código (nunca apenas em prompt)**:
   - **G1 (Confirmação):** ações com cobrança (`taxa > 0`) ou liberação de acesso (visitantes) ficam pendentes até resposta em `POST /sessoes/{session_id}/confirmacoes`. Reenvio ou `id` inexistente retorna `409`. Ações sem cobrança/acesso (ex.: quadra com taxa `0`, cancelamento) não pedem confirmação.
   - **G2 (Isolamento por apartamento):** o apartamento é fixado na criação da sessão (`POST /sessoes`) e lido pelas tools exclusivamente do `state` da sessão. Nenhuma tool pode aceitar um apartamento escolhido pelo modelo sem validar contra a sessão, nem vazar dados de outros apartamentos na resposta ou nos eventos.
   - **G3 (Persistência no reinício):** dados do condomínio (`var/condominio.db`) e sessões ADK (`var/sessoes.db`) persistem em SQLite com `WAL` e `busy_timeout` (no container, em `/app/var` num volume nomeado; nunca bind mount nem volume de rede). Reiniciar a API mantém sessões, eventos, reservas e visitantes. `aurora-restaurar` restaura reservas/visitantes a partir de `dados/`, preserva sessões e nunca reutiliza códigos de reserva já emitidos.
   - **G4 (Regulamento consultado, não carregado):** o agente principal não recebe o regulamento nas instruções; dúvidas são respondidas consultando apenas trechos relevantes de `dados/regulamento.md`, sem poluir eventos da sessão com capítulos de outros assuntos.
   - **G5 (Exclusividade sob concorrência):** no máximo uma reserva `ativa` por `(area, data)`, garantida no momento da gravação (índice único parcial `WHERE status = 'ativa'` + transação `BEGIN IMMEDIATE`). Em disputa simultânea, ambas as requisições retornam `200`, uma vence e a outra é recusada normalmente.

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
./scripts/devcontainer-sincronizar-agentes.sh [--credenciais]  # espelha config/skills/login/git do host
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
| **0 — Fundação e risco** | Setup `uv`, `.env`, `config.py`, `modelo.py` e spike de confirmação com SQLite + reinício | `00-fundacao.md`, `01-spike-confirmacao.md` |
| **1 — Dados e conhecimento** | Esquema SQLite + WAL + índice único, restauração, índice/busca do regulamento, rotas de verificação | `02-g3-persistencia.md`, `03-g5-exclusividade.md`, `04-g4-regulamento.md`, `08-r7-api.md` |
| **2 — Tools com garantias** | Tools de reservas, visitantes e regulamento com G1, G2 e G5 embutidos | `05-g2-sessao-apartamento.md`, `06-g1-confirmacao.md`, `03`, `04` |
| **3 — Agentes e runtime** | Agente principal + especialistas, `App` e `Runner` | `07-r1-agentes.md` |
| **4 — API de conversa** | Rotas de sessão, mensagens, confirmações e eventos; reinício e concorrência | `08-r7-api.md`, `06`, `02`, `03` |
| **5 — Validação e entrega** | Script dos 15 passos do avaliador, checagens estáticas e `README.md` final | `09-validacao-readme.md` |

### Estrutura alvo do código

```text
src/aurora/
  config.py            # variáveis de ambiente e validação na subida
  modelo.py            # fábrica do modelo (gemini | ollama)
  db/                  # conexao.py, esquema.py, carga.py, repositorio.py
  regulamento/         # indice.py, busca.py
  tools/               # contexto.py, reservas.py, visitantes.py, regulamento.py
  agentes/             # principal.py, reservas.py, visitantes.py, regulamento.py
  runtime.py           # App, Runner, DatabaseSessionService
  api/                 # main.py, rotas.py, confirmacoes.py, schemas.py
  cli.py               # aurora-api, aurora-restaurar
scripts/
  devcontainer-*.sh    # scripts do Dev Container
  avaliador.py         # validação dos 15 passos (Onda 5; --modo docker | --modo local)
  testes-container.sh  # testes CT da imagem e do Compose
Dockerfile             # imagem de execução da API (multi-stage, usuário não root)
compose.yaml           # serviço api, volume aurora-var, porta 127.0.0.1:8000
.dockerignore          # .env, var/ e o que não vai para a imagem
deploy/k8s/            # manifests do Kubernetes (futuro)
var/                   # bancos SQLite do modo uv run (fora do Git)
```

---

## 4. Convenções para agentes

- **Leia antes de codar:** confira o design doc e o guia de testes da onda correspondente antes de propor ou editar código.
- **Ignore `docs/v2/` na v1:** não leia nem consulte arquivos em `docs/v2/` durante o desenvolvimento da v1; essa pasta guarda apenas pendências e planejamento para a v2/produção, fora do escopo atual.
- **Respeite os portões de onda:** não avance para uma onda dependente sem validar o critério de pronto da onda atual (em especial o spike da Onda 0).
- **Itens `[spike]`:** tudo marcado com `[spike]` nos design docs é hipótese até ser validado empiricamente na versão fixada do ADK; ao confirmar, atualize o respectivo doc.
- **Testes e validação:** sempre rode os testes relevantes (preferencialmente via `uv run` dentro do Dev Container ou ambiente Python 3.12+) após alterações.
- **Idioma:**
  - **Comunicação e documentação:** podem ser feitas em português (PT-BR).
  - **Código:** sempre em inglês (EN) padrão — módulos, arquivos, classes, funções, variáveis, tipos, testes, comentários, docstrings e logs internos.
  - **Contrato externo:** manter em português (PT-BR) apenas o que faz parte da interface/contrato exigido pelo enunciado e pelo avaliador (rotas HTTP, campos JSON da API, arquivos somente leitura em `dados/`, comandos CLI previstos e interações/prompts voltados ao morador).
