#!/usr/bin/env bash
# CT tests for the image and Compose. Usage: scripts/container-tests.sh [CT-01 CT-02 CT-03 CT-04]
set -uo pipefail
cd "$(dirname "$0")/.."

IMG=aurora-api:local
API_PORT="${AURORA_API_PORT:-18000}"
BASE_URL="http://127.0.0.1:${API_PORT}"
failures=0
ok()   { echo "  ok   $1"; }
fail() { echo "  FAIL $1"; failures=$((failures + 1)); }

# Temporary compose override so CT-02/CT-03 can boot the API without a real GOOGLE_API_KEY
# (uses Ollama provider config, which validates without calling any external LLM on startup).
NO_KEY_OVERRIDE="$(mktemp "${TMPDIR:-/tmp}/aurora-ct-nokey.XXXXXX.yaml")"
CT04_OVERRIDE="$(mktemp "${TMPDIR:-/tmp}/aurora-ct04.XXXXXX.yaml")"
CT04_RESP="$(mktemp "${TMPDIR:-/tmp}/aurora-ct04-resp.XXXXXX.json")"
cleanup() {
  rm -f "$NO_KEY_OVERRIDE" "$CT04_OVERRIDE" "$CT04_RESP" "${CT04_RESP}.code"
}
trap cleanup EXIT

cat > "$NO_KEY_OVERRIDE" <<'EOF'
services:
  api:
    environment:
      LLM_PROVIDER: ollama
EOF

compose_nokey() {
  docker compose -f docker-compose.yaml -f "$NO_KEY_OVERRIDE" "$@"
}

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
  compose_nokey run --rm api aurora-restaurar >/dev/null 2>&1 \
    && ok "aurora-restaurar in the container" || { fail "aurora-restaurar in the container"; return; }

  compose_nokey up -d --wait >/dev/null 2>&1 \
    && ok "docker compose up -d --wait (healthy)" || { fail "docker compose up -d --wait"; return; }

  local body
  body=$(curl -fsS "${BASE_URL}/apartamentos/101/reservas" 2>/dev/null || true)
  grep -q 'RSV-1377' <<<"$body" \
    && ok "GET /apartamentos/101/reservas returns RSV-1377" || fail "GET /apartamentos/101/reservas failed ($body)"

  local port_out
  port_out=$(compose_nokey port api 8000 2>/dev/null || true)
  grep -q "^127\.0\.0\.1:${API_PORT}$" <<<"$port_out" \
    && ok "port published only on 127.0.0.1:${API_PORT}" || fail "unexpected port: $port_out"

  local wal_condo wal_sess
  wal_condo=$(compose_nokey exec -T api python -c "import sqlite3; c=sqlite3.connect('/app/var/condominium.db'); print(c.execute('PRAGMA journal_mode').fetchone()[0])" 2>/dev/null || true)
  wal_sess=$(compose_nokey exec -T api python -c "import sqlite3; c=sqlite3.connect('/app/var/sessions.db'); print(c.execute('PRAGMA journal_mode').fetchone()[0])" 2>/dev/null || true)
  [ "$wal_condo" = "wal" ] && [ "$wal_sess" = "wal" ] \
    && ok "PRAGMA journal_mode = wal on both databases" || fail "unexpected journal_mode (condo=$wal_condo, sess=$wal_sess)"

  compose_nokey stop >/dev/null 2>&1 || true
}

ct03() {
  echo "CT-03 State persisted in volume across container recreation"
  compose_nokey run --rm api aurora-restaurar >/dev/null 2>&1 \
    && ok "aurora-restaurar prepared volume" || { fail "aurora-restaurar failed"; return; }

  compose_nokey up -d --wait >/dev/null 2>&1 \
    && ok "API started before recreation" || { fail "API startup failed"; return; }

  local session_json sid
  session_json=$(curl -fsS -X POST "${BASE_URL}/sessoes" \
    -H 'Content-Type: application/json' \
    -d '{"apartamento":"101"}' 2>/dev/null || true)
  sid=$(python3 -c "import json,sys; print(json.loads(sys.argv[1]).get('session_id',''))" "$session_json" 2>/dev/null || true)
  [ -n "$sid" ] && ok "session created ($sid)" || { fail "POST /sessoes failed ($session_json)"; compose_nokey stop >/dev/null 2>&1 || true; return; }

  # Persist a reservation directly in the volume DB to verify condominium.db survives compose down.
  compose_nokey exec -T api python -c "
import sqlite3
c = sqlite3.connect('/app/var/condominium.db')
c.execute(\"INSERT INTO reservations (code, apartment, area, date, status) VALUES ('RSV-CT0301', '101', 'quadra', '2030-07-01', 'active')\")
c.execute(\"INSERT INTO issued_codes (code) VALUES ('RSV-CT0301')\")
c.commit()
c.close()
" >/dev/null 2>&1 && ok "reservation recorded in volume" || { fail "failed to write test reservation"; compose_nokey stop >/dev/null 2>&1 || true; return; }

  local events_before
  events_before=$(curl -fsS "${BASE_URL}/sessoes/${sid}/eventos" 2>/dev/null || true)

  # Recreate container WITHOUT removing the named volume (-v is NOT used).
  compose_nokey down >/dev/null 2>&1 \
    && ok "docker compose down (volume preserved)" || { fail "docker compose down failed"; return; }

  compose_nokey up -d --wait >/dev/null 2>&1 \
    && ok "docker compose up -d --wait after recreation" || { fail "API restart failed"; return; }

  local events_after
  events_after=$(curl -fsS "${BASE_URL}/sessoes/${sid}/eventos" 2>/dev/null || true)
  [ "$events_after" = "$events_before" ] \
    && ok "session events preserved after container recreation" \
    || fail "session events mismatch (before=$events_before, after=$events_after)"

  local res_after
  res_after=$(curl -fsS "${BASE_URL}/apartamentos/101/reservas" 2>/dev/null || true)
  grep -q 'RSV-CT0301' <<<"$res_after" \
    && ok "reservation RSV-CT0301 preserved after container recreation" \
    || fail "reservation lost after recreation ($res_after)"

  compose_nokey exec -T api aurora-restaurar >/dev/null 2>&1 || true
  compose_nokey stop >/dev/null 2>&1 || true
}

ct04() {
  echo "CT-04 Graceful shutdown during in-flight message"
  cat > "$CT04_OVERRIDE" <<'EOF'
services:
  api:
    environment:
      LLM_PROVIDER: ollama
    command:
      - python
      - -c
      - |
        import asyncio, os, uvicorn
        from collections.abc import AsyncGenerator
        from google.adk.models.base_llm import BaseLlm
        from google.adk.models.llm_request import LlmRequest
        from google.adk.models.llm_response import LlmResponse
        from google.genai import types
        from aurora.interfaces.http.app import create_app

        class SlowFakeLlm(BaseLlm):
            model: str = "slow-fake-llm"
            @classmethod
            def supported_models(cls) -> list[str]:
                return [r"slow-fake-llm"]
            async def generate_content_async(self, llm_request: LlmRequest, stream: bool = False) -> AsyncGenerator[LlmResponse]:
                await asyncio.sleep(6.0)
                yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="Resposta após atraso.")]))

        app = create_app(model=SlowFakeLlm())
        uvicorn.run(app, host=os.getenv("AURORA_HOST", "0.0.0.0"), port=8000, workers=1, timeout_graceful_shutdown=55)
EOF

  docker compose -f docker-compose.yaml -f "$CT04_OVERRIDE" up -d --wait >/dev/null 2>&1 \
    && ok "API started with slow fake model" || { fail "CT-04 API startup failed"; return; }

  local session_json sid
  session_json=$(curl -fsS -X POST "${BASE_URL}/sessoes" \
    -H 'Content-Type: application/json' \
    -d '{"apartamento":"101"}' 2>/dev/null || true)
  sid=$(python3 -c "import json,sys; print(json.loads(sys.argv[1]).get('session_id',''))" "$session_json" 2>/dev/null || true)
  [ -n "$sid" ] && ok "session created ($sid)" || { fail "CT-04 POST /sessoes failed"; docker compose -f docker-compose.yaml -f "$CT04_OVERRIDE" stop >/dev/null 2>&1 || true; return; }

  # Fire slow in-flight message in background, then send SIGTERM via docker compose stop.
  curl -sS -o "$CT04_RESP" -w '%{http_code}' -X POST "${BASE_URL}/sessoes/${sid}/mensagens" \
    -H 'Content-Type: application/json' \
    -d '{"texto":"Oi, demora um pouco"}' > "${CT04_RESP}.code" &
  local curl_pid=$!

  sleep 1.5
  docker compose -f docker-compose.yaml -f "$CT04_OVERRIDE" stop api >/dev/null 2>&1
  wait "$curl_pid" || true

  local http_code
  http_code=$(cat "${CT04_RESP}.code" 2>/dev/null || true)
  rm -f "${CT04_RESP}.code"
  [ "$http_code" = "200" ] \
    && ok "in-flight request completed with HTTP 200 during SIGTERM" \
    || fail "in-flight request failed during stop (http_code=$http_code, body=$(cat "$CT04_RESP"))"

  local cid exit_code
  cid=$(docker compose -f docker-compose.yaml -f "$CT04_OVERRIDE" ps -a -q api | head -n 1)
  exit_code=$(docker inspect -f '{{.State.ExitCode}}' "$cid" 2>/dev/null || echo "unknown")
  [ "$exit_code" = "0" ] \
    && ok "container exited cleanly (ExitCode=0, no SIGKILL)" \
    || fail "unexpected container ExitCode=$exit_code"

  # Restart normally and confirm session events were completely persisted.
  compose_nokey up -d --wait >/dev/null 2>&1 \
    && ok "API restarted normally after graceful shutdown" \
    || { fail "API restart failed after graceful shutdown"; compose_nokey stop >/dev/null 2>&1 || true; return; }
  local ev_count
  ev_count=$(curl -fsS "${BASE_URL}/sessoes/${sid}/eventos" 2>/dev/null | python3 -c "import json,sys; print(len(json.load(sys.stdin)))" 2>/dev/null || echo "0")
  [ "${ev_count:-0}" -ge 2 ] \
    && ok "session events fully persisted after graceful shutdown ($ev_count events)" \
    || fail "incomplete session events after graceful shutdown (count=$ev_count)"

  compose_nokey stop >/dev/null 2>&1 || true
}

targets=("$@"); [ ${#targets[@]} -eq 0 ] && targets=(CT-01 CT-02 CT-03 CT-04)
for a in "${targets[@]}"; do
  case "$a" in
    CT-01) ct01 ;;
    CT-02) ct02 ;;
    CT-03) ct03 ;;
    CT-04) ct04 ;;
    *) echo "$a not implemented yet" ;;
  esac
done
exit $((failures > 0))
