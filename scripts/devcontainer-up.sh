#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE_NAME="aurora-devcontainer"
CONTAINER_NAME="aurora-devcontainer"

REBUILD=false
if [[ "${1:-}" == "--rebuild" ]]; then
  REBUILD=true
fi

if [[ "$REBUILD" == true ]] || ! docker image inspect "$IMAGE_NAME" >/dev/null 2>&1; then
  echo "Construindo imagem $IMAGE_NAME..."
  BUILD_ARGS=()
  if [[ "$REBUILD" == true ]]; then
    BUILD_ARGS+=(--no-cache)
  fi
  docker build "${BUILD_ARGS[@]}" -t "$IMAGE_NAME" -f "$ROOT_DIR/.devcontainer/Dockerfile" "$ROOT_DIR/.devcontainer"
fi

if docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  if [[ "$REBUILD" == true ]]; then
    echo "Recriando container $CONTAINER_NAME..."
    docker rm -f "$CONTAINER_NAME" >/dev/null
  else
    echo "Container $CONTAINER_NAME já está em execução."
    exit 0
  fi
elif docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  if [[ "$REBUILD" == true ]]; then
    docker rm -f "$CONTAINER_NAME" >/dev/null
  else
    echo "Iniciando container existente $CONTAINER_NAME..."
    docker start "$CONTAINER_NAME" >/dev/null
    echo "Container $CONTAINER_NAME iniciado."
    exit 0
  fi
fi

echo "Subindo container $CONTAINER_NAME..."
docker run -d \
  --name "$CONTAINER_NAME" \
  --user vscode \
  --workdir /workspace \
  --add-host=host.docker.internal:host-gateway \
  -p 8000:8000 \
  -p 8001:8001 \
  -e UV_LINK_MODE=copy \
  -e PYTHONUNBUFFERED=1 \
  -v "$ROOT_DIR:/workspace" \
  "$IMAGE_NAME" \
  sleep infinity >/dev/null

docker exec "$CONTAINER_NAME" bash -lc 'if [ -f pyproject.toml ]; then uv sync; else echo "Sem pyproject.toml ainda; rode uv init / uv sync quando criar o projeto."; fi'

echo "Dev Container $CONTAINER_NAME pronto. Use ./scripts/devcontainer-shell.sh para acessar."
