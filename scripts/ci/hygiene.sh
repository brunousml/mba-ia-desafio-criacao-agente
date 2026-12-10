#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

echo "==> [hygiene] Checking uv.lock sync with pyproject.toml"
uv lock --check

echo "==> [hygiene] Checking dados/ integrity (C-02)"
git diff --exit-code be87e1d -- dados/

echo "==> [hygiene] Checking secrets and local DBs are untracked (C-03)"
if git ls-files | grep -Eq '(^|/)\.env$|^var/'; then
  echo "Error: .env or var/ files must not be tracked in Git."
  git ls-files | grep -E '(^|/)\.env$|^var/'
  exit 1
fi
if git grep -lE 'AIza[0-9A-Za-z_-]{20,}'; then
  echo "Error: Potential Google API key found in tracked files above."
  exit 1
fi

echo "==> [hygiene] Checking google-adk exact version pin (C-01)"
uv run --no-project --python 3.12 python -c '
import re, tomllib
from pathlib import Path

data = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
deps = data["project"]["dependencies"]
adk_deps = [d for d in deps if d.startswith("google-adk")]
assert len(adk_deps) == 1, f"Expected 1 google-adk dependency, found: {adk_deps}"
match = re.fullmatch(r"google-adk(?:\[[^\]]+\])?==2\.(\d+)\.(\d+)", adk_deps[0])
assert match, f"google-adk must be pinned to ==2.x.y, found: {adk_deps[0]}"
assert int(match.group(1)) >= 2, f"google-adk must be >= 2.2.0, found: {adk_deps[0]}"
print(f"OK: {adk_deps[0]}")
'

echo "==> [hygiene] Checking container packaging hygiene (C-11)"
uv run --no-project --python 3.12 python -c '
import re
from pathlib import Path

dockerignore = [line.strip() for line in Path(".dockerignore").read_text(encoding="utf-8").splitlines()]
assert ".env" in dockerignore, ".dockerignore must exclude .env"
assert "var/" in dockerignore, ".dockerignore must exclude var/"

dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
assert not re.search(r"^\s*(ARG|ENV)\b.*GOOGLE_API_KEY", dockerfile, re.MULTILINE), (
    "Dockerfile must not define GOOGLE_API_KEY in ARG/ENV"
)
user_matches = re.findall(r"^\s*USER\s+(\S+)", dockerfile, re.MULTILINE)
assert user_matches and user_matches[-1].split(":")[0] not in ("root", "0"), (
    f"Dockerfile must end with a non-root USER, found: {user_matches}"
)

compose = Path("docker-compose.yaml").read_text(encoding="utf-8")
services_block = re.search(r"^services:\n((?:  [^\n]*\n?|\n)*)", compose, re.MULTILINE)
default_services = []
if services_block:
    current = None
    has_profiles = False
    for line in services_block.group(1).splitlines():
        svc_match = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if svc_match:
            if current is not None and not has_profiles:
                default_services.append(current)
            current = svc_match.group(1)
            has_profiles = False
        elif current is not None and re.match(r"^    profiles:\s*", line):
            has_profiles = True
    if current is not None and not has_profiles:
        default_services.append(current)
assert default_services == ["api"], (
    f"docker-compose.yaml must define a single default API service (optional dev services require profiles), found: {default_services}"
)
assert re.search(r"127\.0\.0\.1:(?:\d+|\$\{[^}]+\}):8000", compose), (
    "docker-compose.yaml must bind container port 8000 to 127.0.0.1"
)
assert re.search(r"^\s*-\s*[A-Za-z0-9_][A-Za-z0-9_.-]*:/app/var\b", compose, re.MULTILINE), (
    "docker-compose.yaml must mount a named volume at /app/var (not a bind mount)"
)
grace_match = re.search(r"stop_grace_period:\s*(\d+)s", compose)
assert grace_match and int(grace_match.group(1)) >= 60, (
    "docker-compose.yaml must set stop_grace_period >= 60s"
)
print("OK: packaging hygiene (C-11)")
'

echo "OK: hygiene passed."
