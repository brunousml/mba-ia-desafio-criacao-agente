#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

LAYER="${1:-all}"
VALID_LAYERS=(estatico unit integracao api)

run_layer() {
  local layer="$1"
  echo "==> [tests] Running layer: ${layer}"
  set +e
  uv run pytest -v -m "${layer}"
  local status=$?
  set -e
  if [[ "$status" -eq 5 ]]; then
    echo "INFO: No tests collected in layer '${layer}' yet (skipping)."
    return 0
  fi
  return "$status"
}

if [[ "$LAYER" == "all" ]]; then
  for l in "${VALID_LAYERS[@]}"; do
    run_layer "$l"
  done
  echo "OK: all test layers passed."
  exit 0
fi

for valid in "${VALID_LAYERS[@]}"; do
  if [[ "$LAYER" == "$valid" ]]; then
    run_layer "$LAYER"
    exit 0
  fi
done

echo "Error: invalid test layer '${LAYER}'. Expected one of: ${VALID_LAYERS[*]} or all." >&2
exit 2
