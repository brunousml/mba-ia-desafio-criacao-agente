---
name: git-worktrees
description: >-
  Use this skill whenever creating, operating in, validating, or removing a git
  worktree in this repository. Ensures every worktree lives inside .worktrees/
  at the project root and that the root workspace and scripts ignore its contents.
---

# Git Worktrees in `.worktrees/`

Every git worktree in this repository must be created inside `.worktrees/` at the repository root, keeping the base branch clean and preventing root-level tools or scripts from mixing worktree files with the main workspace.

## Mandatory Rules

1. **Single location:** create worktrees exclusively under `.worktrees/<name>` (never outside the repository and never directly at the root).
2. **Ignored at the root:** `.worktrees/` must remain listed in `.gitignore`, `.dockerignore`, and `[tool.pytest.ini_options].norecursedirs` in `pyproject.toml`.
3. **Isolated scripts:** any script, search command (`find`, `grep`, `rg`), linter, or static check run from the repository root must ignore `.worktrees/`.

## Step-by-Step Workflow

### 1. Verify isolation before creating

Confirm that `.worktrees/` is ignored by Git at the repository root:

```bash
git check-ignore -q .worktrees/
```

If this exits with a non-zero status, add `.worktrees/` to `.gitignore` before continuing.

### 2. Create the dedicated worktree

From the repository root, create the worktree on its own branch:

```bash
git worktree add .worktrees/<name> -b <type>/<name>
```

Example for a delivery wave:

```bash
git worktree add .worktrees/wave-1 -b feat/wave-1
```

### 3. Work and validate inside the worktree

- Run edits, tests (`uv run pytest`), and commits with `.worktrees/<name>` as the working directory.
- Never commit or copy files from `.worktrees/` into the root workspace.
- When writing or running scripts from the root (e.g., `find`, `grep`, static checks), explicitly exclude `.worktrees/`:
  - `find . -path './.worktrees' -prune -o ...`
  - `grep -rn --exclude-dir=.worktrees ...`
  - `rg` respects `.gitignore` automatically.

### 4. Integrate and remove the worktree

After reviewing, testing, and integrating the branch (merge, cherry-pick, or PR):

```bash
git worktree remove .worktrees/<name>
git worktree prune
```

Confirm no stale worktree entries remain:

```bash
git worktree list
```
