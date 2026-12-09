FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# Ferramentas úteis para inspecionar os bancos SQLite (var/*.db) e testar a API
# (a imagem base traz o repositório apt do yarn com chave expirada; não usamos yarn, então removemos)
RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && apt-get update \
    && export DEBIAN_FRONTEND=noninteractive \
    && apt-get install -y --no-install-recommends sqlite3 jq ripgrep \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Instala o gerenciador de pacotes uv (e uvx) com versão fixada
COPY --from=ghcr.io/astral-sh/uv:0.11.8 /uv /uvx /usr/local/bin/

# Agentes de código usados dentro do Dev Container: Claude Code (`claude`) e Antigravity CLI (`agy`).
# Instalados como usuário `vscode` em ~/.local/bin. Os diretórios de estado/cache/venv são criados aqui
# para que os volumes nomeados herdem o dono `vscode`. Nenhuma credencial entra na imagem.
USER vscode
ENV PATH="/home/vscode/.venv/bin:/home/vscode/.local/bin:${PATH}" \
    CLAUDE_CONFIG_DIR="/home/vscode/.claude" \
    UV_PROJECT_ENVIRONMENT="/home/vscode/.venv"
RUN mkdir -p /home/vscode/.claude/projects \
             /home/vscode/.gemini/antigravity-cli \
             /home/vscode/.agents \
             /home/vscode/.cache/uv \
             /home/vscode/.venv \
    && curl -fsSL https://claude.ai/install.sh | bash \
    && curl -fsSL https://antigravity.google/cli/install.sh | bash \
    && claude --version && agy --version
USER root
