#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE_NAME="aurora-devcontainer"
CONTAINER_NAME="aurora-devcontainer"
SCRIPT_DIR="$ROOT_DIR/scripts"
# Bump when the `docker run` mounts/flags below change: old containers are recreated (volumes are kept).
CONFIG_VERSION="3"

PORT_API="${DEVCONTAINER_PORT_API:-8000}"
PORT_ADK="${DEVCONTAINER_PORT_ADK:-8001}"

# Claude Code sessions: the project directory on the host (~/.claude/projects/<path with / and . turned into ->)
# is mounted at ~/.claude/projects/-workspace, the key Claude uses for /workspace inside the container.
# This way `claude --resume` sees the same sessions on both sides.
HOST_SLUG="$(printf '%s' "$ROOT_DIR" | sed 's/[^A-Za-z0-9]/-/g')"
HOST_SESSIONS="$HOME/.claude/projects/$HOST_SLUG"

usage() {
  cat <<'EOF'
Usage: ./scripts/devcontainer-up.sh [--build | --rebuild | --help]

Options:
  --build    Rebuild the image using the Docker cache and recreate the container.
  --rebuild  Rebuild the image without cache (--no-cache) and recreate the container.
  --help     Show this help.

Optional environment variables:
  DEVCONTAINER_PORT_API  Host port for the Aurora API (default: 8000; bound to 127.0.0.1).
  DEVCONTAINER_PORT_ADK  Host port for ADK Web (default: 8001; bound to 127.0.0.1).
EOF
}

BUILD=false
NO_CACHE=false
case "${1:-}" in
  "")
    ;;
  --build)
    BUILD=true
    ;;
  --rebuild)
    BUILD=true
    NO_CACHE=true
    ;;
  -h|--help)
    usage
    exit 0
    ;;
  *)
    echo "error: unknown option: $1" >&2
    usage >&2
    exit 1
    ;;
esac

if ! docker info >/dev/null 2>&1; then
  echo "error: Docker is not reachable. Start the Docker daemon and try again." >&2
  exit 1
fi

if [[ "$BUILD" == true ]] || ! docker image inspect "$IMAGE_NAME" >/dev/null 2>&1; then
  echo "Building image $IMAGE_NAME..."
  if [[ "$NO_CACHE" == true ]]; then
    docker build --no-cache -t "$IMAGE_NAME" -f "$ROOT_DIR/.devcontainer/Dockerfile" "$ROOT_DIR/.devcontainer"
  else
    docker build -t "$IMAGE_NAME" -f "$ROOT_DIR/.devcontainer/Dockerfile" "$ROOT_DIR/.devcontainer"
  fi
fi

# A container created with another configuration version (different mounts/env/flags) is recreated.
if docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER_NAME" && [[ "$BUILD" == false ]]; then
  current_version="$(docker inspect -f '{{index .Config.Labels "aurora.devcontainer.config"}}' "$CONTAINER_NAME" 2>/dev/null || true)"
  if [[ "$current_version" != "$CONFIG_VERSION" ]]; then
    echo "Container configuration changed (version $current_version -> $CONFIG_VERSION); recreating $CONTAINER_NAME (volumes preserved)..."
    docker rm -f "$CONTAINER_NAME" >/dev/null
  fi
fi

if docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  if [[ "$BUILD" == true ]]; then
    echo "Recreating container $CONTAINER_NAME..."
    docker rm -f "$CONTAINER_NAME" >/dev/null
  else
    echo "Container $CONTAINER_NAME is already running."
    "$SCRIPT_DIR/devcontainer-sync-agents.sh" || echo "warning: agent sync failed" >&2
    exit 0
  fi
elif docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  if [[ "$BUILD" == true ]]; then
    docker rm -f "$CONTAINER_NAME" >/dev/null
  else
    echo "Starting existing container $CONTAINER_NAME..."
    docker start "$CONTAINER_NAME" >/dev/null
    echo "Container $CONTAINER_NAME started."
    "$SCRIPT_DIR/devcontainer-sync-agents.sh" || echo "warning: agent sync failed" >&2
    exit 0
  fi
fi

mkdir -p "$HOST_SESSIONS"

echo "Starting container $CONTAINER_NAME (API on 127.0.0.1:$PORT_API, ADK Web on 127.0.0.1:$PORT_ADK)..."
docker run -d \
  --init \
  --name "$CONTAINER_NAME" \
  --label "aurora.devcontainer.config=$CONFIG_VERSION" \
  --user vscode \
  --workdir /workspace \
  --add-host=host.docker.internal:host-gateway \
  -p "127.0.0.1:${PORT_API}:8000" \
  -p "127.0.0.1:${PORT_ADK}:8001" \
  -e UV_LINK_MODE=copy \
  -e UV_PROJECT_ENVIRONMENT=/home/vscode/.venv \
  -e PYTHONUNBUFFERED=1 \
  -e AURORA_HOST=0.0.0.0 \
  -e OLLAMA_API_BASE=http://host.docker.internal:11434 \
  -v "$ROOT_DIR:/workspace" \
  -v aurora-dev-claude:/home/vscode/.claude \
  -v aurora-dev-agy:/home/vscode/.gemini \
  -v aurora-dev-uv-cache:/home/vscode/.cache/uv \
  -v aurora-dev-venv:/home/vscode/.venv \
  -v "$HOST_SESSIONS:/home/vscode/.claude/projects/-workspace" \
  "$IMAGE_NAME" \
  sleep infinity >/dev/null

# Ensure the `vscode` user owns the volumes and directories created by nested bind mounts.
docker exec -u root "$CONTAINER_NAME" chown vscode:vscode \
  /home/vscode/.claude/projects \
  /home/vscode/.cache/uv \
  /home/vscode/.venv

docker exec "$CONTAINER_NAME" bash -lc 'if [ -f pyproject.toml ]; then uv sync; else echo "No pyproject.toml yet; run uv init / uv sync once the project exists."; fi'

"$SCRIPT_DIR/devcontainer-sync-agents.sh" || echo "warning: agent sync failed" >&2

echo "Dev Container $CONTAINER_NAME is ready. Use ./scripts/devcontainer-shell.sh to open it."
