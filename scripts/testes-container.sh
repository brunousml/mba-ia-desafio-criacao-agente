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

alvos=("$@"); [ ${#alvos[@]} -eq 0 ] && alvos=(CT-01)
for a in "${alvos[@]}"; do
  case "$a" in
    CT-01) ct01 ;;
    *) echo "$a ainda não implementado (ondas seguintes)" ;;
  esac
done
exit $((falhas > 0))
