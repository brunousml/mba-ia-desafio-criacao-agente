#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTAINER_NAME="aurora-devcontainer"

if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  "$SCRIPT_DIR/devcontainer-up.sh"
fi

DOCKER_EXEC_FLAGS=(-i)
if [[ -t 0 && -t 1 ]]; then
  DOCKER_EXEC_FLAGS+=(-t)
fi

if [[ $# -eq 0 ]]; then
  exec docker exec "${DOCKER_EXEC_FLAGS[@]}" "$CONTAINER_NAME" bash
else
  exec docker exec "${DOCKER_EXEC_FLAGS[@]}" "$CONTAINER_NAME" "$@"
fi
