# Testes da Onda 5 — Validação e entrega

| | |
| --- | --- |
| Design docs | [09 Validação e README](../09-validacao-readme.md) |
| Camadas | Todas: regressão completa, mais E2E de 15 passos |
| Dublês | Nenhum novo |
| Precisa de chave? | Sim |
| Portão | Script passa nos 15 passos em clone limpo do fork, duas vezes seguidas e uma com `--variante`; checklist de entrega fechado |
| Estratégia | [testes.md](testes.md) · [roteiro manual](manual/onda-5.md) |

## Estratégia nesta onda

Nada novo é construído no produto. Esta onda testa **a entrega como o avaliador vai recebê-la**:

- **Clone limpo, não o diretório de trabalho.** Um `.env` esquecido, um `var/` com dados antigos, um volume do Docker de rodadas anteriores ou uma dependência instalada só na máquina passam despercebidos no diretório de trabalho. A rodada final começa com `git clone` do fork, `cp .env.example .env`, `uv sync` e `docker compose down -v` (volume zerado), igual ao passo 1 do avaliador.
- **Container é o caminho oficial.** As rodadas R-1 a R-3 sobem a API pelo Docker Compose, como o README manda; R-4 confirma que `uv run` continua funcionando.
- **Repetição contra a variação do modelo.** Duas rodadas seguidas mostram se o resultado é estável; `--variante` troca a redação das mensagens, como o avaliador pode fazer.
- **Passo 15 automatizado.** As checagens estáticas (C-01 a C-09) rodam dentro do script, além de rodarem no `pytest`. O README é testado como código: cada `arquivo:símbolo` citado precisa existir (C-09).
- **Regressão completa primeiro.** Só se gasta cota com o E2E depois de `uv run pytest` passar inteiro.

## Pré-condições

- Ondas 0 a 4 passando.
- README final escrito (T-V-06).
- Fork público com tudo na `main`.
- Limites do free tier conferidos na [página de rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) e no AI Studio; três rodadas completas cabem na cota do dia.

## Testes

### Regressão

| Etapa | Critério de passagem |
| --- | --- |
| `uv run pytest` | Todos os testes C, U, I e A passam |

### Estático (passo 15)

| ID | Verifica |
| --- | --- |
| C-01 | ADK fixado em versão exata, série 2, ≥ 2.2.0 |
| C-02 | `dados/` idêntico ao commit `be87e1d` |
| C-03 | `.env` fora do Git; `.env.example` com todos os nomes de variáveis e sem valores; nenhum `AIza` versionado |
| C-04 | Nenhuma tool com parâmetro de apartamento |
| C-05 | Nenhum `output_key`; apartamento escrito só em `criar_sessao` |
| C-06 | Principal com 2 ou mais especialistas |
| C-07 | Principal sem texto do regulamento |
| C-08 | Índice `ux_active_reservation` presente |
| C-09 | README com as seções Arquitetura, Garantias e Como rodar; cada `arquivo:símbolo` da seção Garantias existe |
| C-11 | Empacotamento (`.dockerignore`, `../../../docker-compose.yaml`, `Dockerfile`) conforme a Onda 0 |

### E2E (Gemini)

| Rodada | Ambiente | Critério de passagem |
| --- | --- | --- |
| R-1 | Clone limpo, mensagens do enunciado | Passos 1 a 15 passam |
| R-2 | Mesmo clone, logo em seguida, começando por `aurora-restaurar` | Passos 1 a 15 passam |
| R-3 | Mesmo clone, `--variante` | Passos 1 a 15 passam |
| R-4 | Mesmo clone, `--mode local` (sem container) | Passos 1 a 15 passam |

A regra de nova tentativa é a da Onda 4: um erro de caminho do modelo admite uma nova tentativa do passo; falha de garantia reprova a rodada.

### Conferência manual do README

| Item | Como |
| --- | --- |
| Comandos de "Como rodar" | Executados à mão, copiando do README, no clone limpo: `docker compose run --rm api aurora-restaurar`, `docker compose up`, Ctrl+C e `docker compose up` de novo (passo 13 à mão) |
| Trechos da seção Garantias | Cada trecho citado bate com o código atual |
| Motivo de cada agente | Tabela de Arquitetura coerente com a topologia fixada no spike |

## Como rodar

```bash
git clone <fork> /tmp/aurora-final && cd /tmp/aurora-final
cp .env.example .env    # preencher GOOGLE_API_KEY
uv sync
docker compose down -v  # volume zerado
uv run pytest
./scripts/container-tests.sh
uv run python scripts/evaluator.py                 # R-1 (API no container)
uv run python scripts/evaluator.py                 # R-2
uv run python scripts/evaluator.py --variante      # R-3
uv run python scripts/evaluator.py --mode local    # R-4
```

## Evidência a registrar

- Relatório JSON de cada rodada salvo automaticamente em `var/evaluator-reports/run-<timestamp>-<mode>-<variant>.json` (ou caminho informado via `--output`), estruturado em `metadata`, `summary` (latência p50/p95 e totais) e `steps` (cada passo com `status`, `prompt`, `details`, `error`, `duration_ms` e suas `interactions` de perguntas e respostas).
- Latência medida no lugar da meta proposta no HLD (p95 < 15 s).
- Checklist de entrega do plano marcado.

## Critério de encerramento

- R-1, R-2 e R-3 passam.
- Nenhum item **[spike]** sobrando em `docs/` (`grep -rn "\[spike" docs/`).
- Nenhuma instabilidade não explicada: cada nova tentativa registrada tem causa anotada.
