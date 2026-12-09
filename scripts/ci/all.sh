#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"

RUN_CONTAINER=false
for arg in "$@"; do
  case "$arg" in
    --container) RUN_CONTAINER=true ;;
    *)
      echo "Usage: $0 [--container]" >&2
      exit 2
      ;;
  esac
done

"${SCRIPT_DIR}/hygiene.sh"
"${SCRIPT_DIR}/quality.sh"
"${SCRIPT_DIR}/security.sh"
"${SCRIPT_DIR}/tests.sh" all

if [[ "$RUN_CONTAINER" == "true" ]]; then
  echo "==> [container] Running container tests"
  "${ROOT_DIR}/scripts/testes-container.sh"
fi

echo "OK: all local CI validations passed."
