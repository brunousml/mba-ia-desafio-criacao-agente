#!/usr/bin/env bash
# Open the Antigravity CLI (agy) inside the Dev Container in YOLO mode (--dangerously-skip-permissions; the container is the sandbox).
# Usage: ./scripts/devcontainer-agy.sh [agy args]
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTAINER_NAME="aurora-devcontainer"
if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  "$SCRIPT_DIR/devcontainer-up.sh"
else
  "$SCRIPT_DIR/devcontainer-sync-agents.sh" >/dev/null 2>&1 \
    || echo "warning: agent sync failed (run devcontainer-sync-agents.sh to see the error)" >&2
fi
exec "$SCRIPT_DIR/devcontainer-shell.sh" agy --dangerously-skip-permissions "$@"
