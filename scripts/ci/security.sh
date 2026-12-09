#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

echo "==> [security] Auditing Python dependencies (pip-audit)"
# google-adk==2.2.0 (pinned by F-02/C-01) caps opentelemetry-api<=1.41.1
uv run pip-audit \
  --ignore-vuln CVE-2026-114603 \
  --ignore-vuln CVE-2026-126360

# In GitHub Actions, Gitleaks and Trivy run via their dedicated official actions.
# Locally, run them automatically when available on PATH.
if [[ "${GITHUB_ACTIONS:-}" != "true" ]]; then
  if command -v gitleaks >/dev/null 2>&1; then
    echo "==> [security] Scanning repository for secrets (gitleaks)"
    gitleaks detect --source . --no-banner --redact
  else
    echo "INFO: gitleaks not installed locally (enforced in CI via security.yml)."
  fi

  if command -v trivy >/dev/null 2>&1; then
    echo "==> [security] Scanning lockfile and container configs (trivy fs)"
    trivy fs --scanners vuln,misconfig --severity HIGH,CRITICAL --skip-dirs .venv --skip-dirs .worktrees --skip-dirs .devcontainer --ignore-unfixed --exit-code 1 .
  else
    echo "INFO: trivy not installed locally (enforced in CI via security.yml)."
  fi
fi

echo "OK: security passed."
