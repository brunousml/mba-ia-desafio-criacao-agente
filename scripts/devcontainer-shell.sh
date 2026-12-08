#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTAINER_NAME="aurora-devcontainer"

if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  "$SCRIPT_DIR/devcontainer-up.sh"
fi

if [[ $# -eq 0 ]]; then
  exec docker exec -it "$CONTAINER_NAME" bash
else
  exec docker exec -it "$CONTAINER_NAME" "$@"
fi
