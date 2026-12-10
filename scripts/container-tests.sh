#!/usr/bin/env bash
# CT tests for the image and Compose. Usage: scripts/container-tests.sh [CT-01 ...]
set -uo pipefail
cd "$(dirname "$0")/.."

IMG=aurora-api:local
failures=0
ok()   { echo "  ok   $1"; }
fail() { echo "  FAIL $1"; failures=$((failures + 1)); }

ct01() {
  echo "CT-01 runtime image"
  docker compose build >/dev/null 2>&1 && ok "docker compose build" || { fail "docker compose build"; return; }

  local ls; ls=$(docker run --rm --entrypoint ls "$IMG" -a /app)
  grep -qx '.env' <<<"$ls" && fail "/app contains .env" || ok "no .env in /app"
  grep -qx '.worktrees' <<<"$ls" && fail "/app contains .worktrees" || ok "no .worktrees in /app"
  docker run --rm --entrypoint sh "$IMG" -c 'test -z "$(ls -A /app/var)"' \
    && ok "/app/var is empty" || fail "/app/var has data"

  local uid; uid=$(docker run --rm --entrypoint id "$IMG" -u)
  [ "$uid" != "0" ] && ok "non-root process (uid $uid)" || fail "process runs as root"

  docker run --rm --entrypoint sh "$IMG" -c 'touch /app/dados/x 2>/dev/null' \
    && fail "/app/dados is writable" || ok "/app/dados is read-only"

  docker image inspect "$IMG" --format '{{json .Config.Env}}' | grep -q 'GOOGLE_API_KEY' \
    && fail "GOOGLE_API_KEY baked into the image" || ok "no key in image layers"
}

ct02() {
  echo "CT-02 Compose startup"
  docker compose run --rm api aurora-restaurar >/dev/null 2>&1 \
    && ok "aurora-restaurar in the container" || { fail "aurora-restaurar in the container"; return; }

  docker compose up -d --wait >/dev/null 2>&1 \
    && ok "docker compose up -d --wait (healthy)" || { fail "docker compose up -d --wait"; return; }

  local api_port="${AURORA_API_PORT:-18000}"
  local body
  body=$(curl -fsS "http://127.0.0.1:${api_port}/apartamentos/101/reservas" 2>/dev/null || true)
  grep -q 'RSV-1377' <<<"$body" \
    && ok "GET /apartamentos/101/reservas returns RSV-1377" || fail "GET /apartamentos/101/reservas failed ($body)"

  local port_out
  port_out=$(docker compose port api 8000 2>/dev/null || true)
  grep -q "^127\.0\.0\.1:${api_port}$" <<<"$port_out" \
    && ok "port published only on 127.0.0.1:${api_port}" || fail "unexpected port: $port_out"

  local wal_condo wal_sess
  wal_condo=$(docker compose exec -T api python -c "import sqlite3; c=sqlite3.connect('/app/var/condominium.db'); print(c.execute('PRAGMA journal_mode').fetchone()[0])" 2>/dev/null || true)
  wal_sess=$(docker compose exec -T api python -c "import sqlite3; c=sqlite3.connect('/app/var/sessions.db'); print(c.execute('PRAGMA journal_mode').fetchone()[0])" 2>/dev/null || true)
  [ "$wal_condo" = "wal" ] && [ "$wal_sess" = "wal" ] \
    && ok "PRAGMA journal_mode = wal on both databases" || fail "unexpected journal_mode (condo=$wal_condo, sess=$wal_sess)"

  docker compose stop >/dev/null 2>&1 || true
}

targets=("$@"); [ ${#targets[@]} -eq 0 ] && targets=(CT-01)
for a in "${targets[@]}"; do
  case "$a" in
    CT-01) ct01 ;;
    CT-02) ct02 ;;
    *) echo "$a not implemented yet (later waves)" ;;
  esac
done
exit $((failures > 0))
