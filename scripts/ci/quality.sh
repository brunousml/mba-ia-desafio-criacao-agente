#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

echo "==> [quality] Ruff lint & SAST checks"
if [[ "${GITHUB_ACTIONS:-}" == "true" ]]; then
  uv run ruff check --output-format=github .
else
  uv run ruff check .
fi

echo "==> [quality] Ruff format check"
uv run ruff format --check .

echo "==> [quality] Mypy type checks (src/)"
uv run mypy src

echo "==> [quality] Clean Architecture import contracts (import-linter)"
if [[ -d "src/aurora/domain" ]]; then
  uv run lint-imports
else
  echo "SKIP: src/aurora/domain not present yet (contracts activate from Wave 1 onwards)."
fi

echo "==> [quality] Checking layer marker coverage in tests/"
set +e
uv run pytest --collect-only -q -m "not (estatico or unit or integracao or api)"
status=$?
set -e
if [[ "$status" -eq 0 ]]; then
  echo "Error: Found tests without a layer marker (estatico, unit, integracao, api)."
  exit 1
elif [[ "$status" -ne 5 ]]; then
  echo "Error: pytest collection failed with exit code $status."
  exit "$status"
fi

echo "OK: quality passed."
