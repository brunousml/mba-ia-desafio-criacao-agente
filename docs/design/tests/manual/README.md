# Roteiro de validação manual — Ondas 1 a 5

Complementa os testes automáticos ([Onda 1](../onda-1-dados-conhecimento.md), [Onda 2](../onda-2-tools-garantias.md), [Onda 3](../onda-3-agentes-runtime.md), [Onda 4](../onda-4-api-conversa.md), [Onda 5](../onda-5-validacao-entrega.md)): aqui uma pessoa observa o comportamento. Ondas 1 e 2 não precisam de chave de modelo; Ondas 3, 4 e 5 usam o LLM configurado no `.env`.

| Roteiro | Cobre | Como |
| --- | --- | --- |
| [Onda 1](onda-1.md) | Banco, restauração, WAL, rotas de verificação, container | `curl`, `.http` e `sqlite3` |
| [Onda 2](onda-2.md) | Tools com G1, G2, G4 e G5 | [`run_tool.py`](run_tool.py) e `.http` |
| [Onda 3](onda-3.md) | Agente principal, especialistas e `adk web` | `adk web` e `.http` |
| [Onda 4](onda-4.md) | API de conversa (`/sessoes`, `/mensagens`, `/confirmacoes`, `/eventos`) | `.http` e `scripts/evaluator.py` |
| [Onda 5](onda-5.md) | Mensagens variantes, reinício manual, disputa G5, clone limpo, Passo 15 e relatório JSON | `.http`, `README.md` e `scripts/evaluator.py` |

No roteiro da Onda 2, o `run_tool.py` chama o `FunctionTool` real com um `ToolContext` substituto para testar as tools de forma isolada, antes de exercitar agentes (Onda 3) e a API de conversa completa (Onda 4).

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
# Terminal 1: constrói a imagem atual e sobe a API em http://localhost:8000 (ou AURORA_API_PORT)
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
| 5 | `inicial` | [`onda-3-adk-web.http`](onda-3-adk-web.http) / [`onda-3-verificacao.http`](onda-3-verificacao.http) | Onda 3 |
| 6 | `onda-4` | [`onda-4-api-conversa.http`](onda-4-api-conversa.http) | Onda 4 |
| 7 | `onda-5` | [`onda-5-variante.http`](onda-5-variante.http) / [`onda-5-reinicio-e-entrega.http`](onda-5-reinicio-e-entrega.http) | Onda 5 |

## Antes de começar: automáticos

```bash
./scripts/ci/all.sh
```

Esperado: `OK: all local CI validations passed.`

## Painel Web (Relatórios + Chat Manual)

Além dos arquivos `.http`, é possível interagir com o modelo pelo navegador e inspecionar os relatórios do `scripts/evaluator.py` na mesma interface ([`scripts/evaluator_viewer.html`](../../../../scripts/evaluator_viewer.html)):

```bash
# Com Docker Compose (sobe a API + painel na porta 8001)
docker compose --profile panel up

# Ou com a API já rodando localmente em http://127.0.0.1:8000
python3 scripts/chat_tester_server.py
```

- **Relatórios**: `http://127.0.0.1:8001/#reports` (carrega automaticamente os JSONs de `var/evaluator-reports/`).
- **Chat Manual**: `http://127.0.0.1:8001/#chat` (cria/anexa sessões por apartamento, aprova/recusa/reenvia confirmações G1 e exibe Estado do Apto, Eventos ADK e HTTP Log ao lado do chat).

Guia completo do painel e dos flags de `scripts/evaluator.py`: [docs/painel-testes-e-evaluation.md](../../../painel-testes-e-evaluation.md).

## Registro da execução

| Data | Quem | Commit | Onda 1 | Onda 2 | Observações |
| --- | --- | --- | --- | --- | --- |
| 09/12/2026 | Claude | `f1459bf` | M1-01 a M1-07 ok; M1-08 não executado (sem Docker) | M2-01 a M2-11 ok | Executado com bancos temporários |
| | | | | | |
