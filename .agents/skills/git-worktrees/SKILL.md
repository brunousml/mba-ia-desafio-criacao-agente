---
name: git-worktrees
description: >-
  Use esta skill sempre que precisar criar, operar, validar ou remover uma git
  worktree neste repositório. Garante que toda worktree fique em .worktrees/ na
  raiz do projeto e que a pasta corrente e os scripts ignorem seu conteúdo.
---

# Git Worktrees em `.worktrees/`

Toda worktree deste projeto deve ser criada dentro de `.worktrees/` na raiz do repositório, mantendo a branch base limpa e evitando que ferramentas ou scripts na raiz misturem arquivos de worktrees com o workspace principal.

## Regras obrigatórias

1. **Local único:** crie worktrees exclusivamente em `.worktrees/<nome>` (nunca fora do repositório nem diretamente na raiz).
2. **Ignorado na raiz:** `.worktrees/` deve permanecer listado em `.gitignore`, `.dockerignore` e `[tool.pytest.ini_options].norecursedirs` no `pyproject.toml`.
3. **Scripts isolados:** qualquer script, busca (`find`, `grep`, `rg`), linter ou checagem estática executada a partir da raiz deve ignorar `.worktrees/`.

## Fluxo passo a passo

### 1. Verificar isolamento antes de criar

Confirme que `.worktrees/` está ignorado pelo Git na raiz do repositório:

```bash
git check-ignore -q .worktrees/
```

Se o comando retornar código diferente de `0`, adicione `.worktrees/` ao `.gitignore` antes de prosseguir.

### 2. Criar a worktree dedicada

A partir da raiz do repositório, crie a worktree com uma branch própria:

```bash
git worktree add .worktrees/<nome> -b <tipo>/<nome>
```

Exemplo para uma onda:

```bash
git worktree add .worktrees/onda-1 -b feat/onda-1
```

### 3. Trabalhar e validar dentro da worktree

- Execute edições, testes (`uv run pytest`) e commits com o diretório de trabalho apontando para `.worktrees/<nome>`.
- Nunca commite ou copie arquivos de `.worktrees/` na raiz do repositório.
- Ao escrever ou executar scripts na raiz (ex.: `find`, `grep`, checagens estáticas), exclua explicitamente `.worktrees/`:
  - `find . -path './.worktrees' -prune -o ...`
  - `grep -rn --exclude-dir=.worktrees ...`
  - `rg` respeita `.gitignore` automaticamente.

### 4. Integrar e remover a worktree

Após revisar, testar e integrar a branch (`merge` ou `cherry-pick`/PR):

```bash
git worktree remove .worktrees/<nome>
git worktree prune
```

Confirme que não restaram referências pendentes:

```bash
git worktree list
```
