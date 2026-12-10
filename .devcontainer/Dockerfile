FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# Handy tools to inspect the SQLite databases (var/*.db) and test the API
# (the base image ships the yarn apt repository with an expired key; yarn is unused, so it is removed)
RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && apt-get update \
    && export DEBIAN_FRONTEND=noninteractive \
    && apt-get install -y --no-install-recommends sqlite3 jq ripgrep \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Install the uv package manager (and uvx) at a pinned version
COPY --from=ghcr.io/astral-sh/uv:0.11.8 /uv /uvx /usr/local/bin/

# Coding agents used inside the Dev Container: Claude Code (`claude`) and Antigravity CLI (`agy`).
# Installed for the `vscode` user in ~/.local/bin. State/cache/venv directories are created here
# so the named volumes inherit the `vscode` owner. No credential goes into the image.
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
