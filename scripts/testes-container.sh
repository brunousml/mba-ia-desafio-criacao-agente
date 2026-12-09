#!/usr/bin/env bash
# Testes CT da imagem e do Compose. Uso: scripts/testes-container.sh [CT-01 ...]
set -uo pipefail
cd "$(dirname "$0")/.."

IMG=aurora-api:local
falhas=0
ok()   { echo "  ok   $1"; }
erro() { echo "  FALHA $1"; falhas=$((falhas + 1)); }

ct01() {
  echo "CT-01 imagem de execução"
  docker compose build >/dev/null 2>&1 && ok "docker compose build" || { erro "docker compose build"; return; }

  local ls; ls=$(docker run --rm --entrypoint ls "$IMG" -a /app)
  grep -qx '.env' <<<"$ls" && erro "/app contém .env" || ok "sem .env em /app"
  grep -qx '.worktrees' <<<"$ls" && erro "/app contém .worktrees" || ok "sem .worktrees em /app"
  docker run --rm --entrypoint sh "$IMG" -c 'test -z "$(ls -A /app/var)"' \
    && ok "/app/var vazio" || erro "/app/var com dados"

  local uid; uid=$(docker run --rm --entrypoint id "$IMG" -u)
  [ "$uid" != "0" ] && ok "processo não root (uid $uid)" || erro "processo roda como root"

  docker run --rm --entrypoint sh "$IMG" -c 'touch /app/dados/x 2>/dev/null' \
    && erro "escrita em /app/dados permitida" || ok "/app/dados sem escrita"

  docker image inspect "$IMG" --format '{{json .Config.Env}}' | grep -q 'GOOGLE_API_KEY' \
    && erro "GOOGLE_API_KEY gravada na imagem" || ok "sem chave nas camadas"
}

ct02() {
  echo "CT-02 subida pelo Compose"
  docker compose run --rm api aurora-restaurar >/dev/null 2>&1 \
    && ok "aurora-restaurar no container" || { erro "aurora-restaurar no container"; return; }

  docker compose up -d --wait >/dev/null 2>&1 \
    && ok "docker compose up -d --wait (healthy)" || { erro "docker compose up -d --wait"; return; }

  local body
  body=$(curl -fsS http://127.0.0.1:8000/apartamentos/101/reservas 2>/dev/null || true)
  grep -q 'RSV-1377' <<<"$body" \
    && ok "GET /apartamentos/101/reservas responde RSV-1377" || erro "GET /apartamentos/101/reservas falhou ($body)"

  local port_out
  port_out=$(docker compose port api 8000 2>/dev/null || true)
  grep -q '^127\.0\.0\.1:8000$' <<<"$port_out" \
    && ok "porta publicada apenas em 127.0.0.1:8000" || erro "porta inesperada: $port_out"

  local wal_condo wal_sess
  wal_condo=$(docker compose exec -T api python -c "import sqlite3; c=sqlite3.connect('/app/var/condominio.db'); print(c.execute('PRAGMA journal_mode').fetchone()[0])" 2>/dev/null || true)
  wal_sess=$(docker compose exec -T api python -c "import sqlite3; c=sqlite3.connect('/app/var/sessoes.db'); print(c.execute('PRAGMA journal_mode').fetchone()[0])" 2>/dev/null || true)
  [ "${wal_condo,,}" = "wal" ] && [ "${wal_sess,,}" = "wal" ] \
    && ok "PRAGMA journal_mode = wal nos dois bancos" || erro "journal_mode inesperado (condo=$wal_condo, sess=$wal_sess)"

  docker compose stop >/dev/null 2>&1 || true
}

alvos=("$@"); [ ${#alvos[@]} -eq 0 ] && alvos=(CT-01)
for a in "${alvos[@]}"; do
  case "$a" in
    CT-01) ct01 ;;
    CT-02) ct02 ;;
    *) echo "$a ainda não implementado (ondas seguintes)" ;;
  esac
done
exit $((falhas > 0))
