#!/usr/bin/env bash
# Mirror the host agent settings (Claude Code, Antigravity CLI and Git) into the running
# Dev Container. Idempotent; runs on every `devcontainer-up.sh`, `devcontainer-claude.sh`
# and `devcontainer-agy.sh`.
#
# What is copied (host -> container, read-only on the host):
#   Claude : skills/, commands/, agents/, CLAUDE.md, keybindings.json, settings.json (without hooks,
#            statusLine and plugins, which point to macOS binaries), account/onboarding from ~/.claude.json
#            and trust for /workspace. Keychain credentials only if the container has no login yet
#            (`--credentials` forces a new copy).
#   Agy    : GEMINI.md, antigravity-cli/settings.json (with /workspace as a trusted workspace)
#            and ~/.agents/skills (when present on the host).
#   Git    : user.name, user.email, push.default, init.defaultBranch, pull.rebase and aliases.
# Claude sessions are not copied: they are a bind mount (see devcontainer-up.sh).
# None of this goes into the image or the repository.
set -euo pipefail

CONTAINER_NAME="aurora-devcontainer"
FORCE_CREDENTIALS=false
case "${1:-}" in
  "")
    ;;
  --credentials)
    FORCE_CREDENTIALS=true
    ;;
  -h|--help)
    echo "Usage: ./scripts/devcontainer-sync-agents.sh [--credentials]"
    exit 0
    ;;
  *)
    echo "error: unknown option: $1" >&2
    exit 1
    ;;
esac

if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  echo "error: container $CONTAINER_NAME is not running. Run ./scripts/devcontainer-up.sh first." >&2
  exit 1
fi

HOST_CLAUDE="${HOME}/.claude"
HOST_CLAUDE_JSON="${HOME}/.claude.json"
HOST_GEMINI="${HOME}/.gemini"
HOST_AGENTS="${HOME}/.agents"

ctr() { docker exec "$CONTAINER_NAME" "$@"; }
ctr_in() { docker exec -i "$CONTAINER_NAME" "$@"; }
warn() { echo "  warning: $*" >&2; }

echo "Syncing agent settings to $CONTAINER_NAME..."
ctr mkdir -p /home/vscode/.claude /home/vscode/.gemini/antigravity-cli /home/vscode/.agents

# --- Claude: skills, commands, agents (mirror: anything created only in the container is replaced) ---
if [[ -d "$HOST_CLAUDE" ]]; then
  for dir in skills commands agents; do
    if [[ -d "$HOST_CLAUDE/$dir" ]]; then
      COPYFILE_DISABLE=1 tar -C "$HOST_CLAUDE" --exclude='.trash' --exclude='._*' --exclude='.DS_Store' -cf - "$dir" \
        | ctr_in bash -c 'rm -rf ~/.claude/'"$dir"' && tar --no-same-owner --warning=no-unknown-keyword -xf - -C ~/.claude'
      echo "  claude: $dir/ ok"
    fi
  done
  for file in CLAUDE.md keybindings.json; do
    if [[ -f "$HOST_CLAUDE/$file" ]]; then
      ctr_in bash -c "cat > ~/.claude/$file" < "$HOST_CLAUDE/$file"
      echo "  claude: $file ok"
    fi
  done
fi

# settings.json: host hooks/statusLine/plugins call macOS binaries (iTerm, nvm, orca), so they are left out.
# skipDangerousModePermissionPrompt avoids the interactive YOLO mode warning (the container is the sandbox).
if [[ -f "$HOST_CLAUDE/settings.json" ]]; then
  ctr_in bash -c "jq 'del(.hooks, .statusLine, .enabledPlugins, .extraKnownMarketplaces, .agentPushNotifEnabled)
      + {skipDangerousModePermissionPrompt: true}' > ~/.claude/settings.json.tmp \
      && mv ~/.claude/settings.json.tmp ~/.claude/settings.json" < "$HOST_CLAUDE/settings.json"
  echo "  claude: settings.json ok (without hooks/statusLine/plugins)"
else
  ctr bash -c '
    set -e
    target=~/.claude/settings.json
    [ -f "$target" ] || echo "{}" > "$target"
    jq ". + {skipDangerousModePermissionPrompt: true}" "$target" > "$target.tmp"
    mv "$target.tmp" "$target"
  '
  echo "  claude: default settings.json (YOLO) ok"
fi

# --- Claude: account and onboarding (~/.claude.json becomes $CLAUDE_CONFIG_DIR/.claude.json in the container) ---
if [[ -f "$HOST_CLAUDE_JSON" ]]; then
  ctr_in bash -c '
    set -e
    target=~/.claude/.claude.json
    [ -f "$target" ] || echo "{}" > "$target"
    jq -s "
      .[0] * (.[1] | with_entries(select(.key as \$k |
        [\"oauthAccount\",\"userID\",\"hasCompletedOnboarding\",\"lastOnboardingVersion\",\"firstStartTime\",\"firstStartVersion\",\"claudeCodeFirstTokenDate\"]
        | index(\$k))))
      * {projects: {\"/workspace\": {hasTrustDialogAccepted: true}}}
    " "$target" - > "$target.tmp"
    mv "$target.tmp" "$target"
    chmod 600 "$target"
  ' < "$HOST_CLAUDE_JSON"
  echo "  claude: account/onboarding and /workspace trust ok"
else
  ctr bash -c '
    set -e
    target=~/.claude/.claude.json
    [ -f "$target" ] || echo "{}" > "$target"
    jq ". * {projects: {\"/workspace\": {hasTrustDialogAccepted: true}}}" "$target" > "$target.tmp"
    mv "$target.tmp" "$target"
    chmod 600 "$target"
  '
  echo "  claude: /workspace trust ok"
fi

# --- Claude: credentials (macOS Keychain -> ~/.claude/.credentials.json) ---
if ctr test -s /home/vscode/.claude/.credentials.json && [[ "$FORCE_CREDENTIALS" == false ]]; then
  echo "  claude: login already present in the container (use --credentials to copy again)"
elif [[ "$(uname)" == "Darwin" ]]; then
  if cred="$(security find-generic-password -s 'Claude Code-credentials' -w 2>/dev/null)" && [[ -n "$cred" ]]; then
    printf '%s' "$cred" | ctr_in bash -c 'umask 077; cat > ~/.claude/.credentials.json'
    echo "  claude: login (subscription) copied from Keychain"
  else
    warn "Claude credentials not found/allowed in Keychain; run /login inside the container"
  fi
  unset cred
else
  warn "no Keychain on this host; run /login inside the container"
fi

# --- Antigravity CLI (agy): settings without secrets; the agy login still happens in the container ---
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
    target=~/.gemini/antigravity-cli/settings.json
    [ -f "$target" ] || echo "{}" > "$target"
    jq ".trustedWorkspaces = ((.trustedWorkspaces // []) | map(select(startswith(\"/workspace\") | not)) + [\"/workspace\"])" "$target" > "$target.tmp"
    mv "$target.tmp" "$target"
  '
  echo "  agy: default settings.json (/workspace trusted) ok"
fi
if [[ -d "$HOST_AGENTS/skills" ]]; then
  COPYFILE_DISABLE=1 tar -C "$HOST_AGENTS" --exclude='.trash' --exclude='._*' --exclude='.DS_Store' -cf - skills \
    | ctr_in bash -c 'rm -rf ~/.agents/skills && tar --no-same-owner --warning=no-unknown-keyword -xf - -C ~/.agents'
  echo "  agy: ~/.agents/skills/ ok"
fi

# --- Git: identity and basic preferences in one batch (no keys or host paths are copied) ---
if command -v git >/dev/null 2>&1; then
  {
    for key in user.name user.email push.default init.defaultBranch pull.rebase; do
      if value="$(git config --global --get "$key" 2>/dev/null)"; then
        printf '%s\0%s\0' "$key" "$value"
      fi
    done
    while IFS= read -r -d '' pair; do
      printf '%s\0%s\0' "${pair%%$'\n'*}" "${pair#*$'\n'}"
    done < <(git config --global --null --get-regexp '^alias\.' 2>/dev/null || true)
  } | ctr_in bash -c '
    set -e
    while IFS= read -r -d "" key && IFS= read -r -d "" value; do
      git config --global "$key" "$value"
    done
    git config --global --replace-all safe.directory /workspace
  '
  echo "  git: identity and aliases ok"
fi

echo "Agent settings synced."
