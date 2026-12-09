#!/usr/bin/env bash
# Espelha as configurações dos agentes do host (Claude Code, Antigravity CLI e Git) para dentro do
# Dev Container em execução. Idempotente; roda a cada `devcontainer-up.sh` e a cada
# `devcontainer-claude.sh` / `devcontainer-agy.sh`.
#
# O que vai (host -> container, só leitura no host):
#   Claude : skills/, commands/, agents/, CLAUDE.md, keybindings.json, settings.json (sem hooks,
#            statusLine e plugins, que apontam para binários do macOS), conta/onboarding de ~/.claude.json
#            e a confiança em /workspace. Credenciais do Keychain só se o container ainda não tiver login
#            (`--credenciais` força a recópia).
#   Agy    : GEMINI.md, antigravity-cli/settings.json (com /workspace como workspace confiável)
#            e ~/.agents/skills (quando existir no host).
#   Git    : user.name, user.email, push.default, init.defaultBranch, pull.rebase e aliases.
# As sessões do Claude não são copiadas: são um bind mount (ver devcontainer-up.sh).
# Nada disso entra na imagem nem no repositório.
set -euo pipefail

CONTAINER_NAME="aurora-devcontainer"
FORCAR_CREDENCIAIS=false
case "${1:-}" in
  "")
    ;;
  --credenciais)
    FORCAR_CREDENCIAIS=true
    ;;
  -h|--help)
    echo "Uso: ./scripts/devcontainer-sincronizar-agentes.sh [--credenciais]"
    exit 0
    ;;
  *)
    echo "erro: opção desconhecida: $1" >&2
    exit 1
    ;;
esac

if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  echo "erro: container $CONTAINER_NAME não está em execução. Rode ./scripts/devcontainer-up.sh primeiro." >&2
  exit 1
fi

HOST_CLAUDE="${HOME}/.claude"
HOST_CLAUDE_JSON="${HOME}/.claude.json"
HOST_GEMINI="${HOME}/.gemini"
HOST_AGENTS="${HOME}/.agents"

ctr() { docker exec "$CONTAINER_NAME" "$@"; }
ctr_in() { docker exec -i "$CONTAINER_NAME" "$@"; }
aviso() { echo "  aviso: $*" >&2; }

echo "Sincronizando configurações dos agentes para $CONTAINER_NAME..."
ctr mkdir -p /home/vscode/.claude /home/vscode/.gemini/antigravity-cli /home/vscode/.agents

# --- Claude: skills, commands, agents (espelho: o que foi criado só no container é substituído) ---
if [[ -d "$HOST_CLAUDE" ]]; then
  for dir in skills commands agents; do
    if [[ -d "$HOST_CLAUDE/$dir" ]]; then
      COPYFILE_DISABLE=1 tar -C "$HOST_CLAUDE" --exclude='.trash' --exclude='._*' --exclude='.DS_Store' -cf - "$dir" \
        | ctr_in bash -c 'rm -rf ~/.claude/'"$dir"' && tar --no-same-owner --warning=no-unknown-keyword -xf - -C ~/.claude'
      echo "  claude: $dir/ ok"
    fi
  done
  for arq in CLAUDE.md keybindings.json; do
    if [[ -f "$HOST_CLAUDE/$arq" ]]; then
      ctr_in bash -c "cat > ~/.claude/$arq" < "$HOST_CLAUDE/$arq"
      echo "  claude: $arq ok"
    fi
  done
fi

# settings.json: hooks/statusLine/plugins do host chamam binários do macOS (iTerm, nvm, orca); ficam de fora.
# skipDangerousModePermissionPrompt evita o aviso interativo do modo YOLO (o container é o sandbox).
if [[ -f "$HOST_CLAUDE/settings.json" ]]; then
  ctr_in bash -c "jq 'del(.hooks, .statusLine, .enabledPlugins, .extraKnownMarketplaces, .agentPushNotifEnabled)
      + {skipDangerousModePermissionPrompt: true}' > ~/.claude/settings.json.tmp \
      && mv ~/.claude/settings.json.tmp ~/.claude/settings.json" < "$HOST_CLAUDE/settings.json"
  echo "  claude: settings.json ok (sem hooks/statusLine/plugins)"
else
  ctr bash -c '
    set -e
    alvo=~/.claude/settings.json
    [ -f "$alvo" ] || echo "{}" > "$alvo"
    jq ". + {skipDangerousModePermissionPrompt: true}" "$alvo" > "$alvo.tmp"
    mv "$alvo.tmp" "$alvo"
  '
  echo "  claude: settings.json padrão (YOLO) ok"
fi

# --- Claude: conta e onboarding (~/.claude.json vira $CLAUDE_CONFIG_DIR/.claude.json no container) ---
if [[ -f "$HOST_CLAUDE_JSON" ]]; then
  ctr_in bash -c '
    set -e
    alvo=~/.claude/.claude.json
    [ -f "$alvo" ] || echo "{}" > "$alvo"
    jq -s "
      .[0] * (.[1] | with_entries(select(.key as \$k |
        [\"oauthAccount\",\"userID\",\"hasCompletedOnboarding\",\"lastOnboardingVersion\",\"firstStartTime\",\"firstStartVersion\",\"claudeCodeFirstTokenDate\"]
        | index(\$k))))
      * {projects: {\"/workspace\": {hasTrustDialogAccepted: true}}}
    " "$alvo" - > "$alvo.tmp"
    mv "$alvo.tmp" "$alvo"
    chmod 600 "$alvo"
  ' < "$HOST_CLAUDE_JSON"
  echo "  claude: conta/onboarding e confiança em /workspace ok"
else
  ctr bash -c '
    set -e
    alvo=~/.claude/.claude.json
    [ -f "$alvo" ] || echo "{}" > "$alvo"
    jq ". * {projects: {\"/workspace\": {hasTrustDialogAccepted: true}}}" "$alvo" > "$alvo.tmp"
    mv "$alvo.tmp" "$alvo"
    chmod 600 "$alvo"
  '
  echo "  claude: confiança em /workspace ok"
fi

# --- Claude: credenciais (Keychain do macOS -> ~/.claude/.credentials.json) ---
if ctr test -s /home/vscode/.claude/.credentials.json && [[ "$FORCAR_CREDENCIAIS" == false ]]; then
  echo "  claude: login já presente no container (use --credenciais para recopiar)"
elif [[ "$(uname)" == "Darwin" ]]; then
  if cred="$(security find-generic-password -s 'Claude Code-credentials' -w 2>/dev/null)" && [[ -n "$cred" ]]; then
    printf '%s' "$cred" | ctr_in bash -c 'umask 077; cat > ~/.claude/.credentials.json'
    echo "  claude: login (assinatura) copiado do Keychain"
  else
    aviso "credenciais do Claude não encontradas/liberadas no Keychain; faça /login dentro do container"
  fi
  unset cred
else
  aviso "sem Keychain neste host; faça /login dentro do container"
fi

# --- Antigravity CLI (agy): configuração sem segredos; o login do agy continua sendo feito no container ---
if [[ -f "$HOST_GEMINI/GEMINI.md" ]]; then
  ctr_in bash -c 'cat > ~/.gemini/GEMINI.md' < "$HOST_GEMINI/GEMINI.md"
  echo "  agy: GEMINI.md ok"
fi
if [[ -f "$HOST_GEMINI/antigravity-cli/settings.json" ]]; then
  ctr_in bash -c "jq '.trustedWorkspaces = ((.trustedWorkspaces // []) | map(select(startswith(\"/workspace\") | not)) + [\"/workspace\"])' > ~/.gemini/antigravity-cli/settings.json.tmp \
      && mv ~/.gemini/antigravity-cli/settings.json.tmp ~/.gemini/antigravity-cli/settings.json" \
    < "$HOST_GEMINI/antigravity-cli/settings.json"
  echo "  agy: settings.json ok"
else
  ctr bash -c '
    set -e
    alvo=~/.gemini/antigravity-cli/settings.json
    [ -f "$alvo" ] || echo "{}" > "$alvo"
    jq ".trustedWorkspaces = ((.trustedWorkspaces // []) | map(select(startswith(\"/workspace\") | not)) + [\"/workspace\"])" "$alvo" > "$alvo.tmp"
    mv "$alvo.tmp" "$alvo"
  '
  echo "  agy: settings.json padrão (/workspace confiável) ok"
fi
if [[ -d "$HOST_AGENTS/skills" ]]; then
  COPYFILE_DISABLE=1 tar -C "$HOST_AGENTS" --exclude='.trash' --exclude='._*' --exclude='.DS_Store' -cf - skills \
    | ctr_in bash -c 'rm -rf ~/.agents/skills && tar --no-same-owner --warning=no-unknown-keyword -xf - -C ~/.agents'
  echo "  agy: ~/.agents/skills/ ok"
fi

# --- Git: identidade e preferências básicas em lote (não copia chaves nem caminhos do host) ---
if command -v git >/dev/null 2>&1; then
  {
    for chave in user.name user.email push.default init.defaultBranch pull.rebase; do
      if valor="$(git config --global --get "$chave" 2>/dev/null)"; then
        printf '%s\0%s\0' "$chave" "$valor"
      fi
    done
    while IFS= read -r -d '' par; do
      printf '%s\0%s\0' "${par%%$'\n'*}" "${par#*$'\n'}"
    done < <(git config --global --null --get-regexp '^alias\.' 2>/dev/null || true)
  } | ctr_in bash -c '
    set -e
    while IFS= read -r -d "" chave && IFS= read -r -d "" valor; do
      git config --global "$chave" "$valor"
    done
    git config --global --replace-all safe.directory /workspace
  '
  echo "  git: identidade e aliases ok"
fi

echo "Configurações dos agentes sincronizadas."
