# Roteiro de validação manual — Ondas 1 e 2

Complementa os testes automáticos ([Onda 1](../onda-1-dados-conhecimento.md), [Onda 2](../onda-2-tools-garantias.md)): aqui uma pessoa observa o comportamento. Nada precisa de chave de modelo.

| Roteiro | Cobre | Como |
| --- | --- | --- |
| [Onda 1](onda-1.md) | Banco, restauração, WAL, rotas de verificação, container | `curl` e `sqlite3` |
| [Onda 2](onda-2.md) | Tools com G1, G2, G4 e G5 | [`run_tool.py`](run_tool.py) |

As tools ainda não têm rota HTTP (agentes na Onda 3, API de conversa na Onda 4). O `run_tool.py` chama o `FunctionTool` real, com um `ToolContext` substituto. Ele **não** prova que o modelo escolhe a tool certa nem que a confirmação é retomada pelo `Runner`.

## Preparação

Exige código com a Onda 2 (`6b63aaa` na `main` ou posterior). Antes disso o `run_tool.py` falha com `ImportError`; confira com `git log`.

Rode na raiz do projeto, no Dev Container. Repita os `export` e a função em **cada terminal**.

```bash
uv sync
export CONDOMINIUM_DB=var/manual/condominium.db   # não mexe nos bancos de var/
export SESSIONS_DB=var/manual/sessions.db
tool() { uv run python docs/design/tests/manual/run_tool.py "$@"; }

uv run aurora-restaurar
```

Pré-requisito: porta 8000 livre. Siga a Onda 1 antes da Onda 2; os passos dependem da ordem.

Ao terminar: `rm -rf var/manual`.

## Roteiro HTTP

Caminho curto: um terminal com `./docs/design/tests/manual/manual.sh serve`, outro preparando cada cenário. Depois do `seed`, rode o `.http` inteiro. Os cenários restauram o estado antes de gravar, então podem ser repetidos em qualquer ordem.

Para executar contra o **container do Docker Compose** (volume `aurora-var`, sem precisar de `uv` local): passe `--docker` (ou `export MANUAL_MODE=docker`):

```bash
# Terminal 1: constrói a imagem atual e sobe a API em http://localhost:8000
./docs/design/tests/manual/manual.sh --docker serve

# Terminal 2: prepara o cenário no volume do container e/ou chama tools isoladas
./docs/design/tests/manual/manual.sh --docker seed onda-2-aprovado
./docs/design/tests/manual/manual.sh --docker tool 101 list_my_reservations
```

> Não misture os modos: se a API estiver no container (`--docker serve` ou `docker compose up`), rode o `seed` também com `--docker`.

| Ordem | Preparar (`manual.sh [--docker] seed ...`) | Rodar | Exige |
| --- | --- | --- | --- |
| 1 | `inicial` | [`onda-1-inicial.http`](onda-1-inicial.http) | Onda 1 |
| 2 | `leitura-direta` | [`onda-1-leitura-direta.http`](onda-1-leitura-direta.http) | Onda 1 |
| 3 | `onda-2-negado` | [`onda-2-negado.http`](onda-2-negado.http) | Onda 2 |
| 4 | `onda-2-aprovado` | [`onda-2-aprovado.http`](onda-2-aprovado.http) | Onda 2 |

## Antes de começar: automáticos

```bash
./scripts/ci/all.sh
```

Esperado: `OK: all local CI validations passed.`

## Registro da execução

| Data | Quem | Commit | Onda 1 | Onda 2 | Observações |
| --- | --- | --- | --- | --- | --- |
| 09/12/2026 | Claude | `f1459bf` | M1-01 a M1-07 ok; M1-08 não executado (sem Docker) | M2-01 a M2-11 ok | Executado com bancos temporários |
| | | | | | |
