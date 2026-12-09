# Dev Container — Residencial Aurora

Ambiente de **desenvolvimento** do projeto: Python 3.12, `uv`, `sqlite3`, `jq`, `ripgrep`, Claude Code (`claude`) e Antigravity CLI (`agy`). A imagem de **execução** da API é outra (`Dockerfile` e `compose.yaml` na raiz).

Rode os comandos abaixo **a partir da raiz do repositório, no host**. O container se chama `aurora-devcontainer` e monta o repositório em `/workspace`.

## Ciclo de vida do container

| Comando | O que faz |
| --- | --- |
| `./scripts/devcontainer-up.sh` | Constrói a imagem (se não existir), sobe o container e roda `uv sync` quando houver `pyproject.toml`. |
| `./scripts/devcontainer-up.sh --build` | Reconstrói a imagem usando cache do Docker e recria o container. |
| `./scripts/devcontainer-up.sh --rebuild` | Reconstrói a imagem sem cache (`--no-cache`) e recria o container. |
| `./scripts/devcontainer-shell.sh` | Abre um shell `bash` no container (sobe o container se preciso). |
| `./scripts/devcontainer-shell.sh <comando>` | Roda um comando direto (funciona com ou sem TTY), por exemplo `./scripts/devcontainer-shell.sh uv run aurora-api`. |
| `./scripts/devcontainer-down.sh` | Para e remove o container. Os volumes nomeados (login, cache e `.venv`) são mantidos. |

## Agentes de código

| Comando | O que faz |
| --- | --- |
| `./scripts/devcontainer-claude.sh [args]` | Roda `claude --dangerously-skip-permissions` (modo YOLO) no container. |
| `./scripts/devcontainer-agy.sh [args]` | Roda `agy --dangerously-skip-permissions` (modo YOLO) no container. |
| `./scripts/devcontainer-sincronizar-agentes.sh [--credenciais]` | Reaplica as configurações do host no container (roda sozinho nos comandos acima e no `devcontainer-up.sh`). |

O modo YOLO é intencional: o container é o sandbox, mas `/workspace` é o repositório do host (bind mount), então mudanças em arquivos aparecem no host. Não monte nada além disso no container.

### O que vem do host

| Item | Como chega ao container |
| --- | --- |
| Skills, commands, agents, `CLAUDE.md`, `keybindings.json` de `~/.claude` | Copiados a cada sincronização (espelho: o que for criado só no container é substituído). |
| `settings.json` do Claude | Copiado **sem** `hooks`, `statusLine` e plugins (apontam para binários do macOS: iTerm, nvm, orca). |
| Conta, onboarding e confiança em `/workspace` | Chaves selecionadas de `~/.claude.json`, mescladas no `.claude.json` do container. |
| Login/assinatura do Claude | Copiado do Keychain do macOS para `~/.claude/.credentials.json` **só se o container ainda não tiver login**; `--credenciais` força a recópia. |
| Sessões do Claude deste projeto | Bind mount de `~/.claude/projects/<slug do repo>` em `~/.claude/projects/-workspace`: `claude --resume` vê as mesmas sessões no host e no container (as sessões antigas citam caminhos do host). |
| Git | `user.name`, `user.email`, `push.default`, `init.defaultBranch`, `pull.rebase`, aliases e `safe.directory`. Chaves SSH/GPG **não** vão (o `git push` pelo container exige credencial própria). |
| `agy` | `GEMINI.md`, `antigravity-cli/settings.json` (com `/workspace` confiável) e `~/.agents/skills/` (se existir no host). O login do `agy` não é transferido; faça-o no primeiro uso. |

Os refresh tokens do Claude rotacionam: se o login do host ou o do container deixar de valer, rode `claude /login` no lado afetado (ou `--credenciais` para recopiar do host). Nada disso entra na imagem nem no repositório.

Alterar os mounts/flags do `docker run` em `devcontainer-up.sh` exige subir `CONFIG_VERSAO`; o script recria o container (volumes preservados) quando a versão difere.

> O `devcontainer.json` (VS Code) usa os mesmos volumes e monta o repositório em `/workspace`; a sincronização de configs e o mount de sessões continuam sendo feitos pelos scripts.

Volumes nomeados (sobrevivem a `--build`, `--rebuild` e `devcontainer-down.sh`):

| Volume | Caminho no container | Uso |
| --- | --- | --- |
| `aurora-dev-claude` | `~/.claude` (`CLAUDE_CONFIG_DIR`) | Config e login do Claude Code |
| `aurora-dev-agy` | `~/.gemini` | Config e login do Antigravity CLI |
| `aurora-dev-uv-cache` | `~/.cache/uv` | Cache de downloads/wheels do `uv` |
| `aurora-dev-venv` | `~/.venv` (`UV_PROJECT_ENVIRONMENT`) | Ambiente virtual Linux isolado do `.venv` do host |

Para apagar os logins: `docker volume rm aurora-dev-claude aurora-dev-agy`.

## Comandos do projeto (dentro do container)

Depois de `./scripts/devcontainer-shell.sh`, ou prefixando com `./scripts/devcontainer-shell.sh`:

```bash
uv sync                   # instala as dependências em ~/.venv (sem tocar no .venv do host)
uv run aurora-restaurar   # restaura reservas e visitantes para o estado de dados/
uv run aurora-api         # sobe a API em http://127.0.0.1:8000 (AURORA_HOST=0.0.0.0 no container)
```

Estes comandos usam o `var/` local. O caminho oficial com Docker Compose usa o volume `aurora-var`. Não aponte os dois modos para os mesmos bancos.

## Portas e ambiente

| Porta (container) | Bind no host | Variável para alterar | Uso |
| --- | --- | --- | --- |
| `8000` | `127.0.0.1:8000` | `DEVCONTAINER_PORT_API` | Aurora API |
| `8001` | `127.0.0.1:8001` | `DEVCONTAINER_PORT_ADK` | ADK Web |

Para rodar o Dev Container junto com `docker compose up` (que também usa a porta `8000`), suba o Dev Container em outra porta:

```bash
DEVCONTAINER_PORT_API=8010 ./scripts/devcontainer-up.sh --build
```

O container já define `AURORA_HOST=0.0.0.0` e `OLLAMA_API_BASE=http://host.docker.internal:11434` (com `host.docker.internal` resolvendo para o host).

## Arquivos desta pasta

- `Dockerfile`: imagem de desenvolvimento (Python 3.12, `uv`, `sqlite3`, `jq`, `ripgrep`, `claude`, `agy`).
- `devcontainer.json`: configuração para VS Code e outros clientes de Dev Container (`/workspace`, `--init`, portas, volumes, variáveis e extensões).
- `README.md`: este arquivo.

Scripts relacionados em `scripts/`: `devcontainer-*.sh` (incluindo `devcontainer-sincronizar-agentes.sh`).
