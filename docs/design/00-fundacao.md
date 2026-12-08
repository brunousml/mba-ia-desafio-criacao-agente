# 00 — Fundação

| | |
| --- | --- |
| Requisito | Tecnologias obrigatórias e restrições; regra de não alterar `dados/` |
| Onda | 0 |
| Depende de | nada |
| Habilita | todos os outros docs |
| Passos do avaliador | 1 (`uv sync`, `.env`), 15 (versão fixada, `dados/` intactos, nenhuma chave versionada) |

## Requisitos (EARS)

- **F-01** O sistema DEVE instalar com `uv sync` em Python 3.12 ou superior, com `pyproject.toml` e `uv.lock` versionados.
- **F-02** O sistema DEVE fixar `google-adk` em versão exata (`==2.x.y`), na série 2 e igual ou superior à 2.2.0.
- **F-03** O sistema DEVE ler toda configuração que muda entre ambientes de variáveis de ambiente, carregadas do `.env`.
- **F-04** O `.env` NÃO DEVE estar no Git; o `.env.example` DEVE listar todos os nomes de variáveis, sem valores.
- **F-05** QUANDO `LLM_PROVIDER=gemini`, o sistema DEVE usar `GEMINI_MODEL` com a chave `GOOGLE_API_KEY`.
- **F-06** QUANDO `LLM_PROVIDER=ollama`, o sistema DEVE usar `LiteLlm` com `ollama_chat/<OLLAMA_MODEL>` em `OLLAMA_API_BASE`.
- **F-07** SE `LLM_PROVIDER` tiver valor desconhecido, ou `gemini` sem chave, ENTÃO a subida DEVE falhar com mensagem clara, antes de aceitar requisições.
- **F-08** O sistema NÃO DEVE escrever em `dados/`; os arquivos são só lidos.

## Design

### Projeto

- `uv init --package` com pacote `aurora` em `src/aurora/`.
- Dependências:

| Pacote | Para quê |
| --- | --- |
| `google-adk==2.2.0` | provisório; a versão final sai do spike ([01](01-spike-confirmacao.md)) |
| `fastapi`, `uvicorn[standard]` | API |
| `aiosqlite` | driver async que o `DatabaseSessionService` usa com SQLite **[spike]** |
| `python-dotenv` | carregar o `.env` |
| `litellm` | só para o provider Ollama |
| `httpx` (grupo `dev`) | script do avaliador |

- Comandos expostos em `[project.scripts]`:

```toml
[project.scripts]
aurora-api = "aurora.cli:api"              # sobe em http://localhost:8000
aurora-restaurar = "aurora.cli:restaurar"  # volta reservas e visitantes a dados/
```

Uso: `uv run aurora-api` e `uv run aurora-restaurar`.

### Configuração (`src/aurora/config.py`)

Um `dataclass(frozen=True)` montado uma vez na subida a partir do ambiente (depois de `load_dotenv()`), com validação de F-07. Sem `pydantic-settings`: uma dependência a menos para seis variáveis.

| Variável | Padrão |
| --- | --- |
| `LLM_PROVIDER` | `gemini` |
| `GOOGLE_API_KEY` | (vazio; obrigatório com `gemini`) |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` (ID a conferir no AI Studio) |
| `OLLAMA_MODEL` | `qwen3.8:27b-mlx` |
| `OLLAMA_API_BASE` | `http://localhost:11434` |
| `CONDOMINIO_DB` | `var/condominio.db` |
| `SESSOES_DB` | `var/sessoes.db` |

### Modelo (`src/aurora/modelo.py`)

Uma função `criar_modelo()` usada por todos os agentes. Nenhum agente conhece o provider.

```python
def criar_modelo(cfg: Config):
    if cfg.llm_provider == "gemini":
        return cfg.gemini_model          # o ADK resolve a string como Gemini
    return LiteLlm(model=f"ollama_chat/{cfg.ollama_model}")
```

Retry contra `429` do free tier: configurar no próprio modelo Gemini (opções de retry do cliente `google-genai`), não em volta do `Runner`, porque repetir uma execução no meio grava eventos duplicados **[spike: confirmar como passar as opções de retry na versão fixada]**.

### Higiene do repositório

- `.gitignore` ganha `var/` e `.idea/` (já tem `.env`, `.venv/`, `__pycache__/`).
- Proteção de `dados/`: o script do avaliador roda `git diff --exit-code be87e1d -- dados/` (commit do enunciado).

## Tarefas

| ID | Tarefa |
| --- | --- |
| T-F-01 | Criar o projeto `uv` com Python 3.12 e pacote `aurora` |
| T-F-02 | Adicionar dependências com o ADK fixado em `==2.2.0` (provisório) |
| T-F-03 | `config.py` com validação + `.env.example` |
| T-F-04 | `modelo.py` com os dois providers |
| T-F-05 | `.gitignore` com `var/` e `.idea/` |
| T-F-06 | Smoke test: um agente com uma tool de soma, rodado com Gemini e com Ollama; confirma o ID do modelo Gemini e os limites do free tier |
| T-F-07 | `cli.py` com os dois comandos (corpo real nas ondas 1 e 4) |

## Critério de pronto

- `uv sync` limpo num clone novo.
- Smoke test chama a tool com Gemini; com Ollama, resultado registrado (não bloqueia).
- `git ls-files` não lista `.env` nem nada em `var/`.
