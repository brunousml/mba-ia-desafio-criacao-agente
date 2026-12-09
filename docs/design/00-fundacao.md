# 00 — Fundação

> **Status:** Onda 0 — ✅ concluída em 09/12/2026 (CT-01 passa; CT-02 depende do corpo de `aurora-api`, Onda 1).

| | |
| --- | --- |
| Requisito | Tecnologias obrigatórias e restrições; regra de não alterar `dados/` |
| Onda | 0 |
| Depende de | nada |
| Habilita | todos os outros docs |
| Passos do avaliador | 1 (`uv sync`, `.env`, subida pelo Docker Compose), 15 (versão fixada, `dados/` intactos, nenhuma chave versionada) |

## Requisitos (EARS)

- **F-01** O sistema DEVE instalar com `uv sync` em Python 3.12 ou superior, com `pyproject.toml` e `uv.lock` versionados.
- **F-02** O sistema DEVE fixar `google-adk` em versão exata (`==2.x.y`), na série 2 e igual ou superior à 2.2.0.
- **F-03** O sistema DEVE ler toda configuração que muda entre ambientes de variáveis de ambiente, carregadas do `.env`.
- **F-04** O `.env` NÃO DEVE estar no Git; o `.env.example` DEVE listar todos os nomes de variáveis, sem valores.
- **F-05** QUANDO `LLM_PROVIDER=gemini`, o sistema DEVE usar `GEMINI_MODEL` com a chave `GOOGLE_API_KEY`.
- **F-06** QUANDO `LLM_PROVIDER=ollama`, o sistema DEVE usar `LiteLlm` com `ollama_chat/<OLLAMA_MODEL>` em `OLLAMA_API_BASE`.
- **F-07** SE `LLM_PROVIDER` tiver valor desconhecido, ou `gemini` sem chave, ENTÃO a subida DEVE falhar com mensagem clara, antes de aceitar requisições.
- **F-08** O sistema NÃO DEVE escrever em `dados/`; os arquivos são só lidos.
- **F-09** O sistema DEVE rodar como container: uma imagem Docker construída pelo `Dockerfile` da raiz e um `compose.yaml` que sobe a API em `http://localhost:8000` com `docker compose up` e restaura com `docker compose run --rm api aurora-restaurar`.
- **F-10** A imagem DEVE seguir o modelo doze-fatores para rodar sem mudança no Kubernetes no futuro: configuração só por variáveis de ambiente, estado só no diretório `var/` montado como volume, log em `stdout` e encerramento limpo por `SIGTERM`.
- **F-11** A imagem NÃO DEVE conter segredos nem bancos locais: `.env` e `var/` ficam no `.dockerignore`, e a chave entra só em tempo de execução.

## Design

### Projeto

- `uv init --package` com pacote `aurora` em `src/aurora/`.
- Dependências:

| Pacote | Para quê |
| --- | --- |
| `google-adk[db]==2.2.0` | versão fixada no spike ([01](01-spike-confirmacao.md)); extra `[db]` traz `sqlalchemy` |
| `sqlalchemy[asyncio]` | traz `greenlet`, exigido pelo `DatabaseSessionService` assíncrono |
| `fastapi`, `uvicorn[standard]` | API |
| `aiosqlite` | driver async usado pelo `DatabaseSessionService` com SQLite (`sqlite+aiosqlite:///`) |
| `python-dotenv` | carregar o `.env` |
| `litellm` | só para o provider Ollama |
| `httpx` (grupo `dev`) | script do avaliador |

- Comandos expostos em `[project.scripts]`:

```toml
[project.scripts]
aurora-api = "aurora.cli:api"              # sobe em http://localhost:8000
aurora-restaurar = "aurora.cli:restaurar"  # volta reservas e visitantes a dados/
```

Uso: `uv run aurora-api` e `uv run aurora-restaurar` (fora do container) ou os mesmos comandos dentro da imagem (ver *Container* abaixo).

### Configuração (`src/aurora/config.py`)

Um `dataclass(frozen=True)` montado uma vez na subida a partir do ambiente (depois de `load_dotenv()`), com validação de F-07. Sem `pydantic-settings`: uma dependência a menos para seis variáveis.

| Variável | Padrão |
| --- | --- |
| `LLM_PROVIDER` | `gemini` |
| `GOOGLE_API_KEY` | (vazio; obrigatório com `gemini`) |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite-preview` (ID confirmado no spike; `gemini-3.1-flash-lite` também existe na conta, mas não foi testado) |
| `OLLAMA_MODEL` | `qwen3.8:27b-mlx` |
| `OLLAMA_API_BASE` | `http://localhost:11434` (no container: `http://host.docker.internal:11434`) |
| `CONDOMINIO_DB` | `var/condominio.db` (no container: `/app/var/condominio.db`, no volume) |
| `SESSOES_DB` | `var/sessoes.db` (no container: `/app/var/sessoes.db`, no volume) |
| `AURORA_HOST` | `127.0.0.1` (a imagem define `0.0.0.0`, senão o host não alcança a API) |

### Modelo (`src/aurora/modelo.py`)

Uma função `criar_modelo()` usada por todos os agentes. Nenhum agente conhece o provider.

```python
def criar_modelo(cfg: Config):
    if cfg.llm_provider == "gemini":
        return cfg.gemini_model          # o ADK resolve a string como Gemini
    return LiteLlm(model=f"ollama_chat/{cfg.ollama_model}")
```

Retry contra `429` do free tier: configurar no próprio modelo `Gemini` via `retry_options=types.HttpRetryOptions(attempts=4, initial_delay=1.0, max_delay=30.0)` (confirmado em ADK 2.2.0 / `google-genai` 2.34.0), nunca em volta do `Runner`, porque repetir uma execução no meio grava eventos duplicados.

### Container

O alvo de execução é **container em todo lugar**: Docker Compose na máquina local agora e Kubernetes no futuro, com a mesma imagem. A execução direta com `uv run` continua valendo para desenvolvimento (no host ou no Dev Container). O Dev Container (`.devcontainer/`, comandos em `.devcontainer/README.md`) é o **ambiente de desenvolvimento** (inclui `claude` e `agy`, com login persistido em volumes nomeados); a imagem abaixo é a **imagem de execução** da API, separada dele.

**`Dockerfile` (raiz)**, multi-stage:

1. Estágio `build` a partir de `python:3.12-slim` com o binário do `uv`: copia `pyproject.toml` e `uv.lock`, roda `uv sync --frozen --no-dev --no-install-project` (camada de dependências em cache), depois copia `src/` e roda `uv sync --frozen --no-dev`.
2. Estágio final `python:3.12-slim`: copia o `.venv` e `src/` do estágio anterior e `dados/` do repositório; cria o usuário `aurora` (não root) e o diretório `/app/var`, dono `aurora`; `dados/` fica sem permissão de escrita para ele.
3. `ENV PATH=/app/.venv/bin:$PATH AURORA_HOST=0.0.0.0 CONDOMINIO_DB=/app/var/condominio.db SESSOES_DB=/app/var/sessoes.db PYTHONUNBUFFERED=1`; `VOLUME /app/var`; `EXPOSE 8000`; `USER aurora`; `CMD ["aurora-api"]`.

Nenhum `ARG`/`ENV` com a chave: ela ficaria gravada nas camadas da imagem.

**`compose.yaml` (raiz)**, um único serviço:

```yaml
services:
  api:
    build: .
    image: aurora-api:local
    env_file: .env
    environment:
      OLLAMA_API_BASE: http://host.docker.internal:11434   # sobrepõe o localhost do .env
    ports:
      - "127.0.0.1:8000:8000"     # só o host local enxerga a API
    volumes:
      - aurora-var:/app/var       # volume nomeado, nunca bind mount de ./var (WAL)
    extra_hosts:
      - "host.docker.internal:host-gateway"   # Ollama do host (Linux)
    stop_grace_period: 60s        # cobre uma mensagem inteira antes do SIGKILL
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude')"]
      interval: 10s
      start_period: 20s
volumes:
  aurora-var:
```

| Comando | Efeito |
| --- | --- |
| `docker compose up` | Constrói e sobe em primeiro plano; Ctrl+C para (passo 13 do avaliador sem mudança) |
| `docker compose run --rm api aurora-restaurar` | Restaura no mesmo volume, com a API parada |
| `docker compose logs -f api` | Logs da API |
| `docker compose down -v` | Para e **apaga o volume** (começa do zero) |

Por que volume nomeado e não bind mount de `./var`: no macOS o Docker Desktop compartilha pastas do host por um sistema de arquivos virtual, em que a memória compartilhada do WAL e os locks do SQLite não são confiáveis. O volume nomeado vive no disco da VM Linux. Para inspecionar os bancos, `docker compose exec api python -c ...` ou `docker compose cp api:/app/var ./var-copia`.

**`.dockerignore`**: `.env`, `var/`, `.venv/`, `.git/`, `__pycache__/`, `spike/`, `docs/`, `tests/`, `.idea/`, `.devcontainer/`.

**Kubernetes (futuro, fora da entrega)**: a mesma imagem num `Deployment` com `replicas: 1` e `strategy: Recreate`, `PersistentVolumeClaim` `ReadWriteOnce` (disco de bloco, nunca NFS) montado em `/app/var`, `ConfigMap` com as variáveis sem segredo, `Secret` com `GOOGLE_API_KEY`, probes em `GET /saude`, `terminationGracePeriodSeconds: 60` e restauração como `Job`. Manifests em `deploy/k8s/` quando houver cluster-alvo. Detalhes e o caminho para várias réplicas no [HLD §7](hld.md#7-escalabilidade).

### Higiene do repositório

- `.gitignore` ganha `var/` e `.idea/` (já tem `.env`, `.venv/`, `__pycache__/`).
- `.dockerignore` espelha o `.gitignore` para segredos e bancos (F-11).
- Proteção de `dados/`: o script do avaliador roda `git diff --exit-code be87e1d -- dados/` (commit do enunciado).

### CI (GitHub Actions)

O workflow `.github/workflows/ci.yml` roda automaticamente em todo `pull_request` (e manualmente via `workflow_dispatch`), sem precisar de `GOOGLE_API_KEY`:

- **`static-checks`**: valida `uv lock --check`, integridade de `dados/` contra `be87e1d` (C-02), ausência de `.env`, `var/` e chaves `AIza...` versionadas (C-03), pin exato `google-adk==2.x.y >= 2.2.0` (C-01) e higiene de empacotamento em `.dockerignore`, `Dockerfile` e `compose.yaml` (C-11).
- **`tests`**: instala o ambiente com `uv sync --frozen` em Python 3.12 e executa `uv run pytest -v` (cobrindo a pirâmide sem LLM de todas as ondas).
- **`container`**: prepara `.env` a partir de `.env.example` e executa `./scripts/testes-container.sh` (CT-01 e futuros CT-02..CT-04).

## Tarefas

| ID | Tarefa |
| --- | --- |
| T-F-01 | Criar o projeto `uv` com Python 3.12 e pacote `aurora` |
| T-F-02 | Adicionar dependências com o ADK fixado em `==2.2.0` (fixado pelo spike, [01](01-spike-confirmacao.md)) |
| T-F-03 | `config.py` com validação + `.env.example` |
| T-F-04 | `modelo.py` com os dois providers |
| T-F-05 | `.gitignore` com `var/` e `.idea/` |
| T-F-06 | Smoke test: um agente com uma tool de soma, rodado com Gemini e com Ollama; confirma o ID do modelo Gemini e os limites do free tier |
| T-F-07 | `cli.py` com os dois comandos (corpo real nas ondas 1 e 4); `aurora-api` lê `AURORA_HOST` |
| T-F-08 | `Dockerfile` multi-stage, `.dockerignore` e `compose.yaml` com volume nomeado, porta em `127.0.0.1` e `stop_grace_period` |
| T-F-09 | Teste de fumaça da imagem (CT-01): `docker compose build`, imagem sem `.env` nem `var/` (`docker run --rm aurora-api:local ls -a /app`), processo como não root. Subir e responder no host entra na Onda 1 (CT-02), quando `aurora-api` tiver corpo |
| T-F-10 | Automação de CI no GitHub Actions (`.github/workflows/ci.yml`) disparada em `pull_request` para checagens estáticas (C-01..C-03, C-11), `pytest` e testes de container (`scripts/testes-container.sh`) |

## Critério de pronto

- `uv sync` limpo num clone novo.
- Smoke test chama a tool com Gemini; com Ollama, resultado registrado (não bloqueia).
- `git ls-files` não lista `.env` nem nada em `var/`.
- `docker compose build` termina sem erro; a imagem não contém `.env` nem `var/` com dados; o processo roda como usuário não root.
