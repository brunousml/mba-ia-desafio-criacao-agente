# Design docs — Residencial Aurora

Índice dos design docs do Desafio 6. Cada requisito do enunciado tem um doc com **requisitos (EARS)**, **design**, **tarefas** e **critério de pronto**. Este índice define a **ordem de construção em ondas** e as **dependências** entre os docs.

Execução da Onda 0: [plano da rodada de spike](spike/README.md).

Testes: [estratégia e pirâmide](tests/testes.md), com um arquivo de testes por onda (coluna **Testes** abaixo).

Fontes: `README.md` (enunciado), [`plano-desafio-6.md`](plano-desafio-6.md) (plano e decisões fechadas em 08/12) e `dados/`.

Visão macro (arquitetura, componentes, fluxos, segurança e riscos): [High Level Design](hld.md). Os docs abaixo descem ao nível de cada requisito.

Para as features críticas (G2, G5, G1 e API), os contratos, fluxos detalhados, erros e observabilidade ficam nos [Feature Design Docs](fdd/README.md). Aqui ficam os requisitos EARS, as tarefas e as ondas.

> Convenção: o que depende do comportamento do ADK vem marcado com **[spike]**. É hipótese até o spike da Onda 0 confirmar, e o doc é atualizado com o resultado.

## Os docs

| Doc | Requisito do enunciado | Ondas |
| --- | --- | --- |
| [00-fundacao.md](00-fundacao.md) | Tecnologias obrigatórias, `.env`, modelo, imagem Docker e Compose | 0 |
| [01-spike-confirmacao.md](01-spike-confirmacao.md) | Fatia vertical que tira o risco da Garantia 1 | 0 |
| [02-g3-persistencia.md](02-g3-persistencia.md) | Req. 4 — Garantia 3: nada se perde no reinício | 1, 4 |
| [03-g5-exclusividade.md](03-g5-exclusividade.md) | Req. 6 — Garantia 5: dois moradores, uma reserva | 1, 2, 4 |
| [04-g4-regulamento.md](04-g4-regulamento.md) | Req. 5 — Garantia 4: regulamento consultado, não carregado | 1, 2 |
| [05-g2-sessao-apartamento.md](05-g2-sessao-apartamento.md) | Req. 3 — Garantia 2: cada sessão pertence a um apartamento | 2 |
| [06-g1-confirmacao.md](06-g1-confirmacao.md) | Req. 2 — Garantia 1: cobrança ou acesso só com confirmação | 2, 4 |
| [07-r1-agentes.md](07-r1-agentes.md) | Req. 1 — um assistente, vários especialistas | 3 |
| [08-r7-api.md](08-r7-api.md) | Req. 7 — a API e o contrato | 1, 4 |
| [09-validacao-readme.md](09-validacao-readme.md) | Fluxo do avaliador (15 passos) e README de entrega | 1→5, 5 |

A numeração segue a **ordem de construção**, não a ordem do enunciado.

## Por que essa ordem

A ordem do enunciado (agentes → G1 → G2 → G3 → G4 → G5 → API) não serve para construir, por três motivos:

1. **A Garantia 1 não pode ser testada sozinha.** Ela só funciona de verdade com agentes (R1), sessão persistida (G3) e a rota de confirmações (R7) juntos. É uma dependência circular na prática. O **spike** quebra o ciclo: uma fatia vertical mínima que atravessa as quatro peças antes de qualquer outra coisa. Ele também decide a versão do ADK e a topologia, que afetam R1, G1 e R7.
2. **G3 e G5 são o chão.** O esquema do banco (G3) já nasce com o índice único parcial (G5). Toda tool de reservas e visitantes depende dele.
3. **G2 é um contrato das tools, não uma feature.** A regra "nenhuma tool recebe apartamento" precisa existir **antes** da primeira tool ser escrita, senão vira retrabalho.

## Ondas

| Onda | Status | Objetivo | Docs | Arquivos | Testes | Portão para a próxima onda |
| --- | --- | --- | --- | --- | --- | --- |
| **0 — Fundação e risco** | Concluída | Projeto instalável, imagem Docker construída, CI modular em PR (`scripts/ci/` + *reusable workflows*) e prova de que a confirmação retoma na API própria | [00](00-fundacao.md), [01](01-spike-confirmacao.md) | [config.py](../../src/aurora/infrastructure/config.py), [factory.py](../../src/aurora/infrastructure/llm/factory.py), [cli.py](../../src/aurora/cli.py), [Dockerfile](../../Dockerfile), [compose.yaml](../../docker-compose.yaml), [container-tests.sh](../../scripts/container-tests.sh), [scripts/ci/](../../scripts/ci/), [ci.yml](../../.github/workflows/ci.yml) | [onda 0](tests/onda-0-fundacao-risco.md) | Spike passa: aprovar executa 1 vez, negar não executa, **com SQLite e depois de reiniciar**. Versão do ADK e topologia fixadas |
| **1 — Dados e conhecimento** | Concluída | Clean Architecture (`domain/`, `application/`, `infrastructure/`, `interfaces/`), SQLAlchemy ORM + Alembic, sessões persistidas, regulamento e rotas de verificação | [02](02-g3-persistencia.md), [03](03-g5-exclusividade.md) (esquema/migration), [04](04-g4-regulamento.md) (índice e busca), [08](08-r7-api.md) (verificação) | [domain/entities/](../../src/aurora/domain/entities/), [domain/ports/](../../src/aurora/domain/ports/), [domain/exceptions/](../../src/aurora/domain/exceptions/), [restore_data/](../../src/aurora/application/use_cases/restore_data/), [verification/](../../src/aurora/application/use_cases/verification/), [regulation/](../../src/aurora/application/use_cases/regulation/), [connection.py](../../src/aurora/infrastructure/persistence/connection.py), [models.py](../../src/aurora/infrastructure/persistence/models.py), [migrations/](../../src/aurora/infrastructure/persistence/migrations/), [repository.py](../../src/aurora/infrastructure/persistence/repository.py), [seed_loader.py](../../src/aurora/infrastructure/persistence/seed_loader.py), [markdown_parser.py](../../src/aurora/infrastructure/regulation/markdown_parser.py), [bm25_search.py](../../src/aurora/infrastructure/regulation/bm25_search.py), [session_service.py](../../src/aurora/infrastructure/adk/session_service.py), [schemas.py](../../src/aurora/interfaces/http/schemas.py), [routes.py](../../src/aurora/interfaces/http/routes.py), [app.py](../../src/aurora/interfaces/http/app.py), [cli.py](../../src/aurora/interfaces/cli.py), [evaluator.py](../../scripts/evaluator.py), [container-tests.sh](../../scripts/container-tests.sh) | [onda 1](tests/onda-1-dados-conhecimento.md) | Passo 1 do avaliador passa com a API no container; busca do regulamento devolve o Art. 22 para a pergunta da piscina; índice único recusa a 2ª reserva ativa |
| **2 — Tools com garantias** | Concluída | Casos de uso (1 classe por arquivo), validadores de domínio, catálogo i18n, persistência G5 e tools ADK de reservas, visitantes e regulamento com G1, G2 e G5 embutidos | [05](05-g2-sessao-apartamento.md), [06](06-g1-confirmacao.md) (tools), [03](03-g5-exclusividade.md) (gravação), [04](04-g4-regulamento.md) (tool) | [domain/validators/](../../src/aurora/domain/validators/), [reservations/](../../src/aurora/application/use_cases/reservations/), [visitors/](../../src/aurora/application/use_cases/visitors/), [repository.py](../../src/aurora/infrastructure/persistence/repository.py), [i18n/](../../src/aurora/infrastructure/i18n/), [context.py](../../src/aurora/infrastructure/adk/tools/context.py), [reservations.py](../../src/aurora/infrastructure/adk/tools/reservations.py), [visitors.py](../../src/aurora/infrastructure/adk/tools/visitors.py), [regulation.py](../../src/aurora/infrastructure/adk/tools/regulation.py) | [onda 2](tests/onda-2-tools-garantias.md) | Tools testadas chamando as funções direto (com `ToolContext` falso): nenhuma recebe apartamento, nenhuma devolve dado de outro apartamento |
| **3 — Agentes e runtime** | Concluída | Principal + especialistas, instruções, `App` e `Runner` definitivos | [07](07-r1-agentes.md) | [root.py](../../src/aurora/infrastructure/adk/agents/root.py), [reservations.py](../../src/aurora/infrastructure/adk/agents/reservations.py), [visitors.py](../../src/aurora/infrastructure/adk/agents/visitors.py), [regulation.py](../../src/aurora/infrastructure/adk/agents/regulation.py), [runtime.py](../../src/aurora/infrastructure/adk/runtime.py) | [onda 3](tests/onda-3-agentes-runtime.md) | Fluxo completo funciona no `adk web` (transferências, confirmações, regulamento) |
| **4 — API de conversa** | Concluída | Casos de uso e rotas de sessão, mensagens, confirmações e eventos; reinício; concorrência | [08](08-r7-api.md), [06](06-g1-confirmacao.md) (rota), [02](02-g3-persistencia.md) (reinício), [03](03-g5-exclusividade.md) (disputa) | [conversations/](../../src/aurora/application/use_cases/conversations/), [conversation_gateway.py](../../src/aurora/domain/ports/conversation_gateway.py), [confirmations.py](../../src/aurora/interfaces/http/confirmations.py), [conversation_gateway.py](../../src/aurora/interfaces/http/conversation_gateway.py), [app.py](../../src/aurora/interfaces/http/app.py), [routes.py](../../src/aurora/interfaces/http/routes.py), [schemas.py](../../src/aurora/interfaces/http/schemas.py), [evaluator.py](../../scripts/evaluator.py), [container-tests.sh](../../scripts/container-tests.sh), [onda-4-api-conversa.http](tests/manual/onda-4-api-conversa.http) | [onda 4](tests/onda-4-api-conversa.md) | Script do avaliador passa nos passos 2 a 14 |
| **5 — Validação e entrega** | Concluída | Script completo (passos 1–15 + `--variante`), checagens estáticas `C-01`–`C-09`/`C-11`, `README.md` final e validação em clone limpo | [09](09-validacao-readme.md) | [evaluator.py](../../scripts/evaluator.py), [test_delivery_contracts.py](../../tests/test_delivery_contracts.py), [container-tests.sh](../../scripts/container-tests.sh), [README.md](../../README.md) | [onda 5](tests/onda-5-validacao-entrega.md) | Script passa nos 15 passos com Gemini, em clone limpo; checklist de entrega fechado |

## Grafo de dependências

```mermaid
flowchart TD
    F[00 Fundação<br/>uv, ADK, .env, modelo] --> S[01 Spike confirmação<br/>versão ADK + topologia]
    F --> DB[02 G3 Banco do condomínio<br/>esquema, carga, restauração]
    F --> RI[04 G4 Índice e busca<br/>do regulamento]
    S --> SS[02 G3 Sessões persistidas<br/>DatabaseSessionService]
    DB --> IX[03 G5 Índice único parcial]
    DB --> VR[08 Rotas de verificação]
    S --> G2[05 G2 Contrato: apartamento<br/>vem do state]
    SS --> G2
    G2 --> TR[06 Tools de reservas e visitantes<br/>com confirmação G1]
    IX --> TR
    S --> TR
    RI --> TG[04 Tool + agente do regulamento]
    TR --> AG[07 Agentes e runtime]
    TG --> AG
    SS --> AG
    AG --> API[08 Rotas de conversa<br/>mensagens, confirmações, eventos]
    VR --> API
    API --> V[09 Script do avaliador<br/>+ README]
```

**Caminho crítico:** Fundação → Spike → contrato G2 → tools de reservas (G1 + G2 + G5) → agentes → rotas de conversa → script. Qualquer atraso aqui atrasa a entrega.

**Fora do caminho crítico (paralelizável):** índice e busca do regulamento (só Python puro, sem ADK), rotas de verificação, restauração e o esqueleto do script do avaliador.

## Matriz de rastreabilidade

| Requisito | Passos do avaliador | Doc | Onda em que fica pronto |
| --- | --- | --- | --- |
| Tecnologias, container e entrega | 1, 13, 15 | 00, 09 | 0 / 5 |
| R1 — Agentes e especialistas | 5, 6, 8, 11, 15 | 07 | 3 |
| G1 — Confirmação | 6, 7, 8, 9, 11 | 01, 06 | 4 |
| G2 — Sessão ↔ apartamento | 3, 4, 5, 10, 15 | 05 | 2 (validado na 4) |
| G3 — Reinício | 1, 13 | 02 | 4 |
| G4 — Regulamento | 12, 15 | 04 | 2 (validado na 4) |
| G5 — Exclusividade | 14, 15 | 03 | 4 |
| R7 — API | 2 a 14 | 08 | 4 |
| README | 15 | 09 | 5 |

## Decisões transversais (já fechadas no plano)

- **Execução:** tudo em containers. Imagem Docker única e `docker compose up` localmente; Kubernetes como alvo futuro, com a mesma imagem e uma réplica enquanto o banco for SQLite ([HLD §2 e §7](hld.md#2-arquitetura-geral)). `uv run` continua valendo para desenvolvimento.
- **Armazenamento:** dois SQLite fora do Git (`var/condominium.db`, `var/sessions.db`; no container, `/app/var/` num volume nomeado), modo WAL e tempo de espera em ambos.
- **Topologia:** reservas e visitantes como `sub_agents` (transferência); regulamento como `AgentTool`. Plano B se o spike falhar: tudo por transferência.
- **Modelo:** escolhido por `.env`. Padrão Gemini Flash-Lite com free tier; Ollama via `LiteLlm` para desenvolver.
- **Restauração:** volta reservas e visitantes a `dados/` e **mantém as sessões**.

## Estrutura de código proposta (Clean Architecture)

Referenciada por todos os docs (detalhe em [AGENTS.md](../../AGENTS.md) e [hld.md](hld.md)):

```
src/aurora/
  domain/                # entities/, ports/ (Protocol), exceptions/, validators/ (1 classe/arquivo; zero frameworks)
  application/use_cases/ # restore_data/, verification/, regulation/, reservations/, visitors/, conversations/
  infrastructure/
    config.py            # variáveis de ambiente e locale
    i18n/                # keys.py, loader.py, translator.py, locales/pt_BR.json
    llm/                 # factory.py (Gemini | Ollama LiteLlm)
    persistence/         # connection.py, models.py, migrations/ (Alembic), repository.py, seed_loader.py
    regulation/          # markdown_parser.py, bm25_search.py
    adk/                 # session_service.py, tools/, agents/, runtime.py
  interfaces/
    http/                # schemas.py, routes.py, confirmations.py, conversation_gateway.py, app.py (composition root)
    cli.py               # aurora-api, aurora-restaurar
  cli.py                 # re-export para pyproject.toml
scripts/ci/                  # validações locais e de CI (all.sh, hygiene.sh, quality.sh, security.sh, tests.sh)
scripts/evaluator.py         # os 15 passos (--mode docker | --mode local)
scripts/container-tests.sh  # CT-01 a CT-04
.github/workflows/           # ci.yml orquestrando hygiene.yml, quality.yml, security.yml, tests.yml, container.yml
.agents/skills/              # skills do projeto (ex.: git-worktrees)
.worktrees/                  # git worktrees locais (fora do Git/Docker)
Dockerfile                   # imagem de execução da API
compose.yaml                 # serviço api, volume aurora-var, porta 127.0.0.1:8000
.dockerignore                # .env, var/, .worktrees/ e o que não vai para a imagem
deploy/k8s/                  # manifests do Kubernetes (futuro, fora da entrega)
var/                         # bancos SQLite do modo uv run (fora do Git)
```

> **Convenção de idioma:** toda a documentação permanece em português (PT-BR), enquanto todo o código, módulos, ferramentas (`tools`), testes e contratos internos são escritos em inglês (EN), preservando em português apenas o contrato externo exigido pelo avaliador (rotas HTTP, chaves JSON da API, comandos CLI e arquivos em `dados/`).

## Nomes nos docs e no código

Os exemplos dos design docs e FDDs usam nomes em português da fase de desenho. O código segue o inglês (`AGENTS.md`). Em caso de dúvida, valem estes:

| Nos docs | No código |
| --- | --- |
| `listar_areas`, `verificar_disponibilidade` | `list_areas`, `check_availability` |
| `reservar_area`, `cancelar_reserva`, `listar_minhas_reservas` | `reserve_area`, `cancel_reservation`, `list_my_reservations` |
| `autorizar_visitante`, `listar_meus_visitantes` | `authorize_visitor`, `list_my_visitors` |
| `consultar_regulamento` (parâmetro `pergunta`) | `search_regulation` (parâmetro `query`) |
| parâmetros `data`, `nome` | `date`, `name` |
| `apartamento_da_sessao`, `ferramenta_segura` | `get_session_apartment`, `safe_tool` |
| `criar_reserva`, `area_livre`, `Indisponivel` | `create_reservation`, `is_area_available`, `Unavailable` |
| `NAO_ENCONTREI_RESERVA`, `DATA_INDISPONIVEL`, `SESSAO_INVALIDA` | `MessageKey.TOOL_RESERVATION_NOT_FOUND`, `TOOL_RESERVATION_DATE_UNAVAILABLE`, `TOOL_SESSION_INVALID` (`infrastructure/i18n/`) |
| `confirmacoes_pendentes`, `traduzir`, `montar_resposta`, `verificar_retomada` | `pending_confirmations`, `translate_confirmation`, `build_confirmation_response`, `verify_resumption` (`infrastructure/adk/confirmations/`) |

A API continua falando português: na pendência, `acao` é `reservar_area` ou `autorizar_visitante`, e `detalhes` usa `area`, `data`, `taxa` e `nome`.

## Pontos em aberto

- Data-limite de entrega (não aparece no enunciado).
- ~~ID exato do Gemini Flash-Lite no AI Studio~~ Resolvido na Onda 0: `gemini-3.1-flash-lite-preview` (ver [spike/resultados.md](spike/resultados.md)).
- ~~Itens **[spike]** da Onda 0 (ADK 2.2.0, topologia mista, SQLite WAL, retomada)~~ Resolvidos na Onda 0 (ver [spike/resultados.md](spike/resultados.md)); itens restantes de integração entram nas Ondas 2–4.
