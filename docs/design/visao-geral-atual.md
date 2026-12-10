# Visão geral do que está disponível

Retrato de 10/12/2026: Ondas 0, 1, 2, 3 e 4 implementadas (API completa de verificação e conversa, agentes especialistas, runtime ADK, confirmações G1 e testes automatizados). A arquitetura alvo completa (incluindo entrega final na Onda 5) está no [HLD](hld.md).

**Legenda:** verde = na `main`; cinza tracejado = ainda não existe (Ondas 3 e 4).

## Componentes

```mermaid
flowchart TB
    cliente([curl, .http, avaliador])
    dev([terminal: run_tool.py])

    subgraph interfaces
        http["API FastAPI<br/>GET /saude<br/>GET /apartamentos/{n}/reservas<br/>GET /apartamentos/{n}/visitantes"]
        cli["CLI<br/>aurora-api, aurora-restaurar"]
    end

    subgraph adk["infrastructure/adk"]
        tools["Tools ADK<br/>reservas, visitantes, regulamento"]
        sess["DatabaseSessionService<br/>criado na subida, sem rota"]
        agentes["Agentes e Runner<br/>Onda 3"]
    end

    conversa["Rotas de conversa<br/>sessões, mensagens, confirmações, eventos<br/>Onda 4"]

    subgraph application
        ucBase["Casos de uso<br/>restauração, verificação, busca no regulamento"]
        ucOnda2["Casos de uso<br/>reservar, cancelar, disponibilidade, visitantes"]
    end

    domain["domain<br/>entities/, ports/, exceptions/, validators/"]

    subgraph infrastructure
        repo["Repositório SQLAlchemy<br/>leitura, restauração e gravação BEGIN IMMEDIATE"]
        i18n["i18n<br/>MessageKey + locales/pt_BR.json"]
        bm25["Parser e busca BM25"]
        seed["Leitor de dados/"]
    end

    condo[("condominium.db<br/>SQLite WAL")]
    sessoes[("sessions.db<br/>SQLite WAL")]
    dados[/"dados/ (somente leitura)<br/>JSON e regulamento.md"/]

    cliente --> http
    dev --> tools
    cli --> http
    cli --> ucBase
    http --> ucBase
    tools --> ucOnda2
    tools --> ucBase
    tools --> i18n
    ucBase --> domain
    ucOnda2 --> domain
    ucBase --> repo
    ucBase --> bm25
    ucBase --> seed
    ucOnda2 --> repo
    repo --> condo
    sess --> sessoes
    seed --> dados
    bm25 --> dados

    conversa -.-> agentes
    agentes -.-> tools
    agentes -.-> sess

    classDef main fill:#d8f0d8,stroke:#2e7d32,color:#000
    classDef futuro fill:#eeeeee,stroke:#888888,color:#555,stroke-dasharray:5 5
    class http,cli,sess,tools,ucBase,ucOnda2,domain,repo,i18n,bm25,seed,condo,sessoes,dados main
    class agentes,conversa futuro
```

As setas para os repositórios mostram o fluxo em execução. No código, `application/` depende só dos contratos de `domain/ports/`, e `infrastructure/` os implementa.

## Subida da API

```mermaid
sequenceDiagram
    participant C as aurora-api
    participant A as app (lifespan)
    participant D as condominium.db
    participant S as sessions.db
    C->>A: inicia
    A->>D: banco não existe? cria o esquema e carrega dados/
    A->>A: indexa o regulamento (14 capítulos, 96 artigos)
    A->>S: abre o serviço de sessões
    A-->>C: pronto, /saude responde 200
```

Se o banco já existe, os dados são mantidos. Para voltar ao estado inicial: `aurora-restaurar`.

## Reserva pela tool (Onda 2)

Hoje só é exercitada pelo terminal, com um `ToolContext` substituto.

```mermaid
sequenceDiagram
    participant Q as run_tool.py
    participant T as reserve_area
    participant U as ReserveArea
    participant D as condominium.db
    Q->>T: area, data (apartamento vem do state)
    T->>U: precisa de confirmação?
    alt área com taxa, sem resposta
        T-->>Q: pede confirmação, nada gravado
    else negada
        T-->>Q: rejeitada, nada gravado
    else aprovada ou taxa zero
        T->>U: executa
        U->>D: BEGIN IMMEDIATE + índice ux_active_reservation
        D-->>Q: created (código) ou unavailable
    end
```

## Dados

| Banco | Conteúdo |
| --- | --- |
| `condominium.db` | `apartments`, `areas`, `reservations`, `visitors`, `issued_codes` |
| `sessions.db` | tabelas do ADK |

Caminhos em `var/` (`uv run`) ou `/app/var` no volume `aurora-var` (`docker compose up`, publicado em `127.0.0.1:8000`).

## Situação das garantias

| Garantia | Na `main` (Ondas 1 e 2) | Falta |
| --- | --- | --- |
| G1 Confirmação | decisão de confirmar e defesa em profundidade nas tools e casos de uso | rota de confirmações e retomada (Onda 4) |
| G2 Isolamento | apartamento lido exclusivamente do `state` (`get_session_apartment`) | fixar na criação da sessão (Onda 4) |
| G3 Reinício | bancos persistentes (WAL) e restauração sem repetir códigos | validar conversa após reinício (Onda 4) |
| G4 Regulamento | índice, busca BM25 e tool `search_regulation` (até 2 artigos de 1 capítulo) | agente e eventos (Ondas 3 e 4) |
| G5 Exclusividade | índice único parcial + gravação transacional `BEGIN IMMEDIATE` | disputa pela API (Onda 4) |

## Como experimentar

Roteiros e sequências `.http`: [testes manuais](tests/manual/README.md).
