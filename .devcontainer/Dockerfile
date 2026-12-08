FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# Ferramentas úteis para inspecionar os bancos SQLite (var/*.db) e testar a API
RUN apt-get update \
    && export DEBIAN_FRONTEND=noninteractive \
    && apt-get install -y --no-install-recommends sqlite3 jq \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Instala o gerenciador de pacotes uv (e uvx)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/
