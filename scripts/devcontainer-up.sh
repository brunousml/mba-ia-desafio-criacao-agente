#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE_NAME="aurora-devcontainer"
CONTAINER_NAME="aurora-devcontainer"
SCRIPT_DIR="$ROOT_DIR/scripts"
# Mude quando os mounts/flags do `docker run` abaixo mudarem: containers antigos são recriados (volumes ficam).
CONFIG_VERSAO="3"

PORT_API="${DEVCONTAINER_PORT_API:-8000}"
PORT_ADK="${DEVCONTAINER_PORT_ADK:-8001}"

# Sessões do Claude Code: o diretório do projeto no host (~/.claude/projects/<caminho com / e . virando ->)
# é montado em ~/.claude/projects/-workspace, a chave que o Claude usa para /workspace dentro do container.
# Assim `claude --resume` enxerga as mesmas sessões nos dois lados.
SLUG_HOST="$(printf '%s' "$ROOT_DIR" | sed 's/[^A-Za-z0-9]/-/g')"
SESSOES_HOST="$HOME/.claude/projects/$SLUG_HOST"

uso() {
  cat <<'EOF'
Uso: ./scripts/devcontainer-up.sh [--build | --rebuild | --help]

Opções:
  --build    Reconstrói a imagem usando cache do Docker e recria o container.
  --rebuild  Reconstrói a imagem sem cache (--no-cache) e recria o container.
  --help     Exibe esta ajuda.

Variáveis de ambiente opcionais:
  DEVCONTAINER_PORT_API  Porta no host para a Aurora API (padrão: 8000; bind em 127.0.0.1).
  DEVCONTAINER_PORT_ADK  Porta no host para o ADK Web (padrão: 8001; bind em 127.0.0.1).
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
    uso
    exit 0
    ;;
  *)
    echo "erro: opção desconhecida: $1" >&2
    uso >&2
    exit 1
    ;;
esac

if ! docker info >/dev/null 2>&1; then
  echo "erro: Docker não está acessível. Inicie o daemon do Docker e tente novamente." >&2
  exit 1
fi

if [[ "$BUILD" == true ]] || ! docker image inspect "$IMAGE_NAME" >/dev/null 2>&1; then
  echo "Construindo imagem $IMAGE_NAME..."
  if [[ "$NO_CACHE" == true ]]; then
    docker build --no-cache -t "$IMAGE_NAME" -f "$ROOT_DIR/.devcontainer/Dockerfile" "$ROOT_DIR/.devcontainer"
  else
    docker build -t "$IMAGE_NAME" -f "$ROOT_DIR/.devcontainer/Dockerfile" "$ROOT_DIR/.devcontainer"
  fi
fi

# Container criado com outra versão de configuração (ex.: mounts/env/flags diferentes) é recriado.
if docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER_NAME" && [[ "$BUILD" == false ]]; then
  versao_atual="$(docker inspect -f '{{index .Config.Labels "aurora.devcontainer.config"}}' "$CONTAINER_NAME" 2>/dev/null || true)"
  if [[ "$versao_atual" != "$CONFIG_VERSAO" ]]; then
    echo "Configuração do container mudou (versão $versao_atual -> $CONFIG_VERSAO); recriando $CONTAINER_NAME (volumes preservados)..."
    docker rm -f "$CONTAINER_NAME" >/dev/null
  fi
fi

if docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  if [[ "$BUILD" == true ]]; then
    echo "Recriando container $CONTAINER_NAME..."
    docker rm -f "$CONTAINER_NAME" >/dev/null
  else
    echo "Container $CONTAINER_NAME já está em execução."
    "$SCRIPT_DIR/devcontainer-sincronizar-agentes.sh" || echo "aviso: sincronização dos agentes falhou" >&2
    exit 0
  fi
elif docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  if [[ "$BUILD" == true ]]; then
    docker rm -f "$CONTAINER_NAME" >/dev/null
  else
    echo "Iniciando container existente $CONTAINER_NAME..."
    docker start "$CONTAINER_NAME" >/dev/null
    echo "Container $CONTAINER_NAME iniciado."
    "$SCRIPT_DIR/devcontainer-sincronizar-agentes.sh" || echo "aviso: sincronização dos agentes falhou" >&2
    exit 0
  fi
fi

mkdir -p "$SESSOES_HOST"

echo "Subindo container $CONTAINER_NAME (API em 127.0.0.1:$PORT_API, ADK Web em 127.0.0.1:$PORT_ADK)..."
docker run -d \
  --init \
  --name "$CONTAINER_NAME" \
  --label "aurora.devcontainer.config=$CONFIG_VERSAO" \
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
  -v "$SESSOES_HOST:/home/vscode/.claude/projects/-workspace" \
  "$IMAGE_NAME" \
  sleep infinity >/dev/null

# Garante permissão do usuário `vscode` nos volumes e diretórios criados por bind mounts aninhados.
docker exec -u root "$CONTAINER_NAME" chown vscode:vscode \
  /home/vscode/.claude/projects \
  /home/vscode/.cache/uv \
  /home/vscode/.venv

docker exec "$CONTAINER_NAME" bash -lc 'if [ -f pyproject.toml ]; then uv sync; else echo "Sem pyproject.toml ainda; rode uv init / uv sync quando criar o projeto."; fi'

"$SCRIPT_DIR/devcontainer-sincronizar-agentes.sh" || echo "aviso: sincronização dos agentes falhou" >&2

echo "Dev Container $CONTAINER_NAME pronto. Use ./scripts/devcontainer-shell.sh para acessar."
