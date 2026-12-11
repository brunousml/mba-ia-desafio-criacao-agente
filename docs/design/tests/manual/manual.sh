#!/usr/bin/env bash
# Manual test driver (local or Docker Compose container).
# `serve` keeps data (the API seeds an empty database on startup).
# Idempotent: every scenario restores the initial state before seeding.
# Usage: manual.sh [--docker] serve | seed <inicial|leitura-direta|onda-2-negado|onda-2-aprovado|onda-4|onda-5> | tool <args...>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here/../../../.."

mode="${MANUAL_MODE:-local}"
if [[ "${1:-}" == "--docker" || "${1:-}" == "--container" ]]; then
  mode="docker"
  shift
fi

if [[ "$mode" == "local" ]]; then
  export CONDOMINIUM_DB=var/manual/condominium.db SESSIONS_DB=var/manual/sessions.db
fi

compose_exec() {
  if docker compose ps --status running --services </dev/null 2>/dev/null | grep -qx api; then
    docker compose exec -T api "$@"
  else
    docker compose run --rm -T --no-deps api "$@"
  fi
}

run_restore() {
  if [[ "$mode" == "docker" ]]; then
    compose_exec aurora-restaurar
  else
    uv run aurora-restaurar
  fi
}

run_python() {
  if [[ "$mode" == "docker" ]]; then
    compose_exec python "$@"
  else
    uv run python "$@"
  fi
}

tool() {
  if [[ "$mode" == "docker" ]]; then
    compose_exec python - "$@" < "$here/run_tool.py"
  else
    uv run python "$here/run_tool.py" "$@"
  fi
}

require_wave_2() {
  run_python -c "from aurora.infrastructure.adk.tools import build_reservation_tools" </dev/null 2>/dev/null || {
    if [[ "$mode" == "docker" ]]; then
      echo "Cenário exige o código da Onda 2 na imagem. Reconstrua com: docker compose build" >&2
    else
      echo "Cenário exige o código da Onda 2." >&2
    fi
    exit 1
  }
}

insert_direct_reservation() {
  run_python -c '
import os, sqlite3
db = os.environ.get("CONDOMINIUM_DB", "var/condominium.db")
conn = sqlite3.connect(db, timeout=5.0)
try:
    with conn:
        conn.execute(
            "INSERT INTO reservations(code, apartment, area, date) VALUES(?, ?, ?, ?)",
            ("RSV-MANUAL", "102", "quadra", "2030-05-01"),
        )
finally:
    conn.close()
'
}

case "${1:-}" in
  serve)
    if [[ "$mode" == "docker" ]]; then
      exec docker compose up --build
    else
      exec uv run aurora-api
    fi
    ;;
  tool)
    shift
    tool "$@"
    ;;
  seed)
    case "${2:-}" in
      inicial)
        run_restore ;;
      leitura-direta)
        run_restore
        insert_direct_reservation ;;
      onda-2-negado)
        require_wave_2
        run_restore
        tool 101 reserve_area area=salao-de-festas date=2030-03-16
        tool 101 cancel_reservation area=salao-de-festas date=2030-03-16
        tool 101 reserve_area area=churrasqueira date=2030-04-20 --deny
        tool 101 authorize_visitor "name=João Silva" date=2030-04-20 --deny ;;
      onda-2-aprovado)
        require_wave_2
        run_restore
        tool 101 reserve_area area=churrasqueira date=2030-04-20 --approve
        tool 101 authorize_visitor "name=João Silva" date=2030-04-20 --approve ;;
      onda-4|onda-5)
        run_restore ;;
      *)
        grep -m1 '^# Usage' "$here/manual.sh" >&2; exit 2 ;;
    esac
    ;;
  *)
    grep -m1 '^# Usage' "$here/manual.sh" >&2; exit 2 ;;
esac
