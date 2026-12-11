# Instalação e Execução — Residencial Aurora

Este guia descreve como configurar o ambiente, instalar dependências, executar a API do **Residencial Aurora** (via Docker Compose ou localmente com `uv`) e validar o funcionamento.

---

## 1. Pré-requisitos

### Caminho oficial (Docker)
- **Docker** e **Docker Compose v2** (`docker compose`)

### Desenvolvimento local (sem container)
- **Python 3.12+**
- **`uv`** ([instalação oficial](https://docs.astral.sh/uv/getting-started/installation/))

### Provedor de LLM
- **Gemini (padrão):** chave de API do [Google AI Studio](https://aistudio.google.com/) (`GOOGLE_API_KEY`).
- **Ollama (opcional):** servidor Ollama rodando localmente na porta `11434` com o modelo configurado baixado.

---

## 2. Configuração do ambiente (`.env`)

A partir da raiz do repositório, copie o arquivo de exemplo e preencha suas credenciais:

```bash
cp .env.example .env
```

> **Atenção:** o arquivo `.env` está no `.gitignore` e no `.dockerignore` — nunca versione chaves de API nem credenciais. Variáveis deixadas em branco no `.env` são tratadas como ausentes e assumem o valor padrão.

### Variáveis de ambiente

| Variável | Padrão local (`uv run`) | Valor no `../docker-compose.yaml` | Obrigatória | Descrição |
| --- | --- | --- | --- | --- |
| `LLM_PROVIDER` | `gemini` | *(do `.env`)* | Não | Provedor de LLM: `gemini` ou `ollama`. |
| `GOOGLE_API_KEY` | *(vazio)* | *(do `.env`)* | Sim, se `LLM_PROVIDER=gemini` | Chave da API do Google AI Studio. |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite-preview` | *(do `.env`)* | Não | Modelo Gemini utilizado pelos agentes. |
| `OLLAMA_MODEL` | `qwen3.8:27b-mlx` | *(do `.env`)* | Não | Modelo Ollama quando `LLM_PROVIDER=ollama`. |
| `OLLAMA_API_BASE` | `http://localhost:11434` | `http://host.docker.internal:11434` | Não | URL base da API do Ollama. |
| `CONDOMINIUM_DB` | `var/condominium.db` | `/app/var/condominium.db` | Não | Caminho do banco SQLite de dados do condomínio. |
| `SESSIONS_DB` | `var/sessions.db` | `/app/var/sessions.db` | Não | Caminho do banco SQLite de sessões do ADK. |
| `AURORA_HOST` | `127.0.0.1` | `0.0.0.0` | Não | Host de bind do servidor HTTP (`uvicorn`). |
| `AURORA_LOCALE` | `pt-BR` | *(do `.env`)* | Não | Idioma das mensagens ao morador (`pt-BR`). |
| `AURORA_API_PORT` | `8000` | `8000` | Não | Porta no host mapeada pelo Docker Compose para a API (`127.0.0.1:<porta>:8000`). |
| `AURORA_ADK_WEB_PORT` | `18001` | `18001` | Não | Porta no host mapeada pelo perfil `adk` (`adk-web`). |
| `LOG_LEVEL` | `INFO` | *(padrão `INFO`)* | Não | Nível de log da aplicação (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |

Exemplo mínimo de `.env` usando Gemini:

```env
LLM_PROVIDER=gemini
GOOGLE_API_KEY=sua_chave_aqui
```

Exemplo mínimo de `.env` usando Ollama local:

```env
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen3.8:27b-mlx
```

---

## 3. Execução com Docker Compose (caminho oficial)

O container usa uma imagem multi-stage (`Dockerfile`), usuário não-root (`uid 1000`), monta `dados/` como somente leitura em `/app/dados` e persiste os bancos SQLite (em modo `WAL`) no volume nomeado `aurora-var` (`/app/var`). A porta é exposta apenas em `127.0.0.1:8000`.

> **Migrações automáticas na subida:** sempre que o container (ou `aurora-api` local) sobe, o `lifespan` da API executa automaticamente as migrações pendentes do Alembic (`alembic upgrade head`) de forma idempotente antes de marcar `/saude` como `200 OK`. Na primeira inicialização (volume vazio), o seed inicial de `dados/` também é carregado automaticamente; nos reinícios seguintes, os dados existentes são preservados.

### 3.1. Subir a API

Em primeiro plano (logs no terminal; `Ctrl+C` para parar):

```bash
docker compose up --build
```

Ou em segundo plano (detached):

```bash
docker compose up -d --build
```

### 3.2. Restaurar os dados iniciais do condomínio (quando necessário)

```bash
docker compose run --rm api aurora-restaurar
```

Esse comando aplica migrações pendentes e restaura reservas e visitantes a partir de `dados/` (`apartamentos.json`, `areas.json`, `reservas.json`, `visitantes.json`) para `/app/var/condominium.db`, preservando sessões existentes em `/app/var/sessions.db` e sem reutilizar códigos de reserva já emitidos.

### 3.3. Operações úteis com Docker Compose

```bash
# Acompanhar logs da API
docker compose logs -f api

# Verificar status e healthcheck do container
docker compose ps

# Parar e remover o container (mantendo o volume com os bancos)
docker compose down

# Parar, remover o container e apagar completamente o volume dos bancos
docker compose down -v
```

---

## 4. Execução local com `uv` (sem container)

> **Importante:** não execute o modo container e o modo `uv run` simultaneamente na porta `8000` nem tente compartilhar os mesmos bancos. O container usa o volume `aurora-var`, enquanto `uv run` usa o diretório local `var/`.

### 4.1. Instalar dependências

```bash
uv sync
```

### 4.2. Restaurar os dados iniciais

```bash
uv run aurora-restaurar
```

### 4.3. Subir a API

```bash
uv run aurora-api
```

A API ficará disponível em `http://127.0.0.1:8000`.

---

## 5. Ambiente de desenvolvimento (Dev Container)

O repositório oferece um Dev Container em `.devcontainer/` com Python 3.12, `uv`, `sqlite3`, `jq` e acesso ao Ollama do host (`host.docker.internal`).

```bash
# Construir e subir o Dev Container
./scripts/devcontainer-up.sh

# Abrir um shell interativo no Dev Container
./scripts/devcontainer-shell.sh

# Executar um comando diretamente dentro do Dev Container
./scripts/devcontainer-shell.sh uv run pytest

# Parar e remover o Dev Container
./scripts/devcontainer-down.sh
```

Mais detalhes em [`.devcontainer/README.md`](../.devcontainer/README.md).

---

## 6. Verificação rápida da API

Com a API em execução em `http://127.0.0.1:8000`, verifique o healthcheck e as rotas diretas de consulta:

```bash
# Healthcheck (esperado: 200 {"status":"ok"})
curl -s http://127.0.0.1:8000/saude

# Reservas iniciais do apartamento 101 (esperado: inclui RSV-1377)
curl -s http://127.0.0.1:8000/apartamentos/101/reservas

# Visitantes iniciais do apartamento 302 (esperado: inclui Marina Duarte)
curl -s http://127.0.0.1:8000/apartamentos/302/visitantes
```

Você também pode executar o script avaliador automatizado:

```bash
# Contra a API rodando no Docker (padrão)
uv run python scripts/evaluator.py --until 1

# Contra a API rodando localmente com uv run
uv run python scripts/evaluator.py --mode local --until 1
```

---

## 7. Validações e testes locais

O projeto disponibiliza scripts modulares em `scripts/ci/` (os mesmos executados no GitHub Actions):

```bash
# Todas as validações locais (hygiene, quality, security, tests)
./scripts/ci/all.sh

# Incluindo testes da imagem Docker e Compose (exige Docker)
./scripts/ci/all.sh --container

# Executar camadas individuais
./scripts/ci/hygiene.sh
./scripts/ci/quality.sh
./scripts/ci/security.sh
./scripts/ci/tests.sh all           # opções: static, unit, integration, api, all
./scripts/container-tests.sh        # testes de container (CT-01, CT-02)
```

---

## 8. Solução de problemas comuns

- **`GOOGLE_API_KEY is required when LLM_PROVIDER='gemini'`**: verifique se o arquivo `.env` existe na raiz do projeto e se `GOOGLE_API_KEY` está preenchida sem aspas extras.
- **Porta `8000` já em uso (`address already in use`)**: encerre o processo local (`uv run aurora-api`) ou o container anterior (`docker compose down`) antes de subir novamente.
- **Ollama inacessível de dentro do container**: certifique-se de que o Ollama no host está escutando conexões externas (`OLLAMA_HOST=0.0.0.0`) e de que `LLM_PROVIDER=ollama` está definido no `.env`. O `../docker-compose.yaml` já aponta `OLLAMA_API_BASE` para `http://host.docker.internal:11434`.
- **Reset completo do ambiente**:
  - Para restaurar apenas reservas e visitantes mantendo sessões: execute `aurora-restaurar` (local ou via `docker compose run --rm api aurora-restaurar`).
  - Para zerar também sessões e esquema de banco: no Docker use `docker compose down -v`; no modo local remova os arquivos em `var/`.


