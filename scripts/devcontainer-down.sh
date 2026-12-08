#!/usr/bin/env bash
set -euo pipefail

CONTAINER_NAME="aurora-devcontainer"

if docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  echo "Parando e removendo container $CONTAINER_NAME..."
  docker rm -f "$CONTAINER_NAME" >/dev/null
  echo "Container $CONTAINER_NAME removido."
else
  echo "Container $CONTAINER_NAME não existe."
fi
