#!/usr/bin/env bash
# Abre o Claude Code dentro do Dev Container em modo YOLO (--dangerously-skip-permissions; o container é o sandbox).
# Config, skills, login e sessões vêm do host (ver devcontainer-sincronizar-agentes.sh).
# Uso: ./scripts/devcontainer-claude.sh [args do claude]
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTAINER_NAME="aurora-devcontainer"
if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  "$SCRIPT_DIR/devcontainer-up.sh"
else
  "$SCRIPT_DIR/devcontainer-sincronizar-agentes.sh" >/dev/null 2>&1 \
    || echo "aviso: sincronização dos agentes falhou (rode devcontainer-sincronizar-agentes.sh para ver o erro)" >&2
fi
exec "$SCRIPT_DIR/devcontainer-shell.sh" claude --dangerously-skip-permissions "$@"
