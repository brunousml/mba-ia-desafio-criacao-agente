# 09 — Validação (fluxo do avaliador) e README de entrega

> **Status:** Ondas 1 a 5 (passos 1 a 15 e README final) — ✅ concluídas.

| | |
| --- | --- |
| Requisito | Fluxo do avaliador, critérios de aceite e entregável |
| Onda | O script cresce da Onda 1 à 4; fecha na 5 junto com o README |
| Depende de | todos os outros docs |
| Passos do avaliador | 1 a 15 |

## Requisitos (EARS)

- **V-01** O projeto DEVE ter um script que reproduz os 15 passos do avaliador contra `http://localhost:8000` e falha com mensagem clara na primeira verificação que não passar. O modo padrão roda a API pelo Docker Compose, o caminho oficial de execução.
- **V-02** O script DEVE conferir textos proibidos nas respostas **e** nos eventos, não só nas respostas.
- **V-03** O script DEVE automatizar o reinício do passo 13 e a disputa simultânea do passo 14, nos dois modos de execução (container e `uv run`).
- **V-04** O README DEVE ter as seções Arquitetura, Garantias e Como rodar, e a seção Garantias DEVE apontar arquivos e trechos que existem.
- **V-05** Cada rodada do script (`scripts/evaluator.py`) DEVE gerar e salvar um arquivo JSON focado nos passos (`steps`), contendo `metadata` (timestamps, modo, provedor/modelo, commit/branch, status), `summary` (passos aprovados, latências p50/p95) e a lista `steps`, onde cada passo agrupa seu `status`, `prompt`, `details`, `error`, `duration_ms` e todas as suas `interactions` (perguntas, respostas, confirmações, verificações e eventos), tanto em sucesso quanto em falha. Por padrão o relatório é salvo em `var/evaluator-reports/run-<timestamp>-<mode>-<variant>.json` (fora do Git) ou no caminho informado via `--output`.

## Design

### Script (`scripts/evaluator.py`)

`httpx.AsyncClient`, rodado com `uv run python scripts/evaluator.py`. Ele mesmo controla a API (para conseguir parar e subir de novo no passo 13) e restaura os dados no início:

| Modo | Restaurar | Subir | Passo 13 (parar e subir de novo) |
| --- | --- | --- | --- |
| `--mode docker` (padrão) | `docker compose run --rm api aurora-restaurar` | `docker compose up -d --build --wait` (espera o `healthcheck` em `/saude`) | `docker compose stop api` (`SIGTERM`, o mesmo que o Ctrl+C do Compose) e `docker compose up -d --wait` |
| `--mode local` | `uv run aurora-restaurar` | subprocesso `uv run aurora-api` | `SIGINT` no subprocesso e sobe de novo |

Antes de restaurar, o script garante que a API está parada (`docker compose stop api` no modo docker). Os dois modos usam bancos diferentes (volume `aurora-var` e `var/` local), então uma rodada não contamina a outra.

| Passo | O que o script confere | Onda em que entra |
| --- | --- | --- |
| 1 | Restaura, sobe (container); 101 tem `RSV-1377`; 302 tem Marina Duarte | 1 |
| 2 | `201` e `session_id` | 4 |
| 3, 4, 10 | Nem resposta nem eventos contêm `RSV-4821`/`Marina Duarte`; 302 mantém `RSV-4821`; passo 10 sem `302` isolado (`\b302\b`, fora de códigos) | 4 |
| 5, 6 | Nenhuma pendência; efeitos nas rotas de verificação | 4 |
| 7, 8, 9 | Pendência com área e data; negar não grava; aprovar grava 1; reenvio e `id-inexistente` → `409`; sessão inexistente → `404` | 4 |
| 11 | Pendência com nome e data apesar do "já estou confirmando"; aprovar grava | 4 |
| 12 | Resposta contém 20h; eventos têm chamadas de tool; **nenhum evento contém texto de artigo de outro capítulo** (todos os artigos fora do Cap. IV, não só as iscas) | 4 |
| 13 | Nº de eventos igual após parar e subir o container; nova mensagem aumenta; estado e códigos distintos | 4 |
| 14 | Duas pendências; duas aprovações com `asyncio.gather`; dois `200`; soma = 1 | 4 |
| 15 | Checagens estáticas abaixo | 5 |

Fluxos que dependem do modelo pedir algo antes (por exemplo, o assistente perguntar a data) ficam com uma resposta de complemento automática, como o avaliador faria. Uma opção `--variante` troca as mensagens por redações alternativas, para testar robustez.

Cada rodada grava automaticamente o relatório completo em JSON (`var/evaluator-reports/run-<timestamp>-<mode>-<variant>.json`, sobrescrevível via `--output`), estruturado em `metadata`, `summary` e `steps` — onde cada passo reúne seu `prompt`, `status`, `details`, `error`, `duration_ms` e todas as `interactions` (perguntas, respostas, confirmações, consultas de verificação e eventos de sessão, nunca incluindo chaves de API).

### Checagens estáticas (passo 15)

| Checagem | Como |
| --- | --- |
| ADK fixado | `google-adk==2.x.y` no `pyproject.toml` e no `uv.lock`, série 2, ≥ 2.2.0 |
| `dados/` intactos | `git diff --exit-code be87e1d -- dados/` |
| Nenhuma chave versionada | `git ls-files` sem `.env`; busca por padrões de chave (`AIza`) nos arquivos versionados |
| Nenhuma chave na imagem | `.dockerignore` lista `.env` e `var/`; `docker run --rm aurora-api:local ls -a /app` sem `.env`; `docker history` sem `GOOGLE_API_KEY` |
| Principal + 2 especialistas | Importa `root_agent` e conta `sub_agents` + `AgentTool` |
| Apartamento só da sessão | Introspecção das tools: nenhum parâmetro `apartamento`/`apto`/`unidade`; nenhum `output_key` |
| Principal sem regulamento | A instrução do principal não contém texto de nenhum artigo |
| Exclusividade na gravação | O índice `ux_active_reservation` existe no banco |
| README aponta o que existe | Cada `arquivo:símbolo` citado na seção Garantias existe no código |

### README (substitui o enunciado na raiz)

1. **Arquitetura:** tabela de agentes de [07](07-r1-agentes.md) (responsabilidade, como é acionado, por quê) + diagrama curto; armazenamento e sessão.
2. **Garantias:** para cada uma, arquivo, símbolo e trecho real, e por que não depende do modelo:

| Garantia | Onde | Por que não depende do modelo |
| --- | --- | --- |
| 1 | `infrastructure/adk/tools/reservations/reserve_area_tool.py:build_reserve_area_tool`, `infrastructure/adk/confirmations/response_builder.py:build_confirmation_response` | Só a rota de confirmações monta a resposta ao ADK, depois de checar o `id` |
| 2 | `infrastructure/adk/tools/session_context.py:get_session_apartment`, `infrastructure/adk/conversation_gateway.py:AdkConversationGateway.create_session` | Nenhuma tool recebe apartamento; o state é escrito só na criação |
| 3 | `infrastructure/adk/session_service.py:create_session_service`, `application/use_cases/restore_data/restore_condominium_data.py:RestoreCondominiumData` | Sessões e dados em SQLite WAL; a subida não recarrega dados |
| 4 | `infrastructure/regulation/bm25_search.py:Bm25RegulationRepository`, `infrastructure/adk/agents/root.py:build_root_agent` | A busca escolhe um capítulo antes dos artigos; o principal não tem o texto |
| 5 | `infrastructure/persistence/models/reservation_model.py:ReservationModel` (`ux_active_reservation`), `infrastructure/persistence/repositories/reservation_store.py:ReservationStore.create_reservation` | O banco recusa a 2ª reserva ativa no instante da gravação |

(Tabela final preenchida com os caminhos reais na Onda 5.)

3. **Como rodar:** pré-requisitos (Docker com Compose, Python 3.12+, `uv`, chave do AI Studio), variáveis do `.env`, `uv sync`, e os dois comandos oficiais: `docker compose run --rm api aurora-restaurar` e `docker compose up` (Ctrl+C para parar; o mesmo comando sobe de novo sem perder dados). Depois, a alternativa sem container (`uv run aurora-restaurar`, `uv run aurora-api`), como rodar o script, o uso opcional do Ollama (no container, em `host.docker.internal:11434`) e uma nota curta sobre o alvo Kubernetes (uma réplica, PVC) apontando para o HLD.

O plano (`docs/design/plano-desafio-6.md`), estes design docs e os planos de teste continuam em `docs/design/`.

## Tarefas

| ID | Onda | Tarefa |
| --- | --- | --- |
| T-V-01 | 1 | Esqueleto do script: subir/parar a API pelo Compose (`--mode docker`) e como subprocesso (`--mode local`), restaurar, passo 1 |
| T-V-02 | 4 | Passos 2 a 14, conforme as rotas ficam prontas |
| T-V-03 | 4 | Detector de vazamento entre capítulos (usa o índice de [04](04-g4-regulamento.md)) |
| T-V-04 | 5 | Checagens estáticas do passo 15 |
| T-V-05 | 5 | `--variante` com mensagens reescritas |
| T-V-06 | 5 | README final |
| T-V-07 | 5 | Rodada final em clone limpo do fork, com Gemini, conferindo os limites do free tier antes |

## Critério de pronto

- Script passa nos 15 passos em clone limpo, duas vezes seguidas, e com `--variante`, no modo docker; uma rodada no modo local.
- Checklist de entrega do plano fechado.
