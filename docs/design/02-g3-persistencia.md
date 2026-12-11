# 02 — Garantia 3: nada se perde no reinício

> **Status:** Onda 1 — ✅ concluída · Onda 4 — ✅ concluída.

| | |
| --- | --- |
| Requisito | Req. 4 (Garantia 3) e o comando de restauração |
| Onda | 1 (banco, carga, restauração, sessões) e 4 (teste de reinício pela API) |
| Depende de | [00 Fundação](00-fundacao.md); [01 Spike](01-spike-confirmacao.md) para a config do serviço de sessão |
| Habilita | [03 G5](03-g5-exclusividade.md), [05 G2](05-g2-sessao-apartamento.md), tools de [06](06-g1-confirmacao.md), rotas de [08](08-r7-api.md) |
| Passos do avaliador | 1 (restaurar e subir), 13 (reinício) |

## Requisitos (EARS)

- **G3-01** QUANDO a API sobe e o arquivo `CONDOMINIUM_DB` não existe, o sistema DEVE criar o esquema e carregar os dados de `dados/`.
- **G3-02** QUANDO a API sobe e o banco já existe, o sistema NÃO DEVE alterar reservas nem visitantes.
- **G3-03** QUANDO `aurora-restaurar` roda, o sistema DEVE deixar reservas e visitantes iguais a `dados/` e DEVE manter as sessões.
- **G3-04** O sistema DEVE gravar sessões e eventos em `SESSIONS_DB` com `DatabaseSessionService`, de modo que, depois do reinício, a mesma sessão devolva os mesmos eventos e aceite novas mensagens.
- **G3-05** Cancelar uma reserva DEVE mudar o status para `cancelled`; o sistema NÃO DEVE apagar linhas de reserva fora da restauração.
- **G3-06** O sistema DEVE registrar todo código de reserva emitido, para que nenhum código se repita, nem depois de uma restauração.

## Design

### Banco do condomínio (`src/aurora/infrastructure/persistence/` + `domain/ports/`)

Camada de persistência estruturada em **Clean Architecture**: `domain/ports/` define os contratos `CondominiumRepository` e `SeedDataSource` (sem dependência de SQLAlchemy/SQLite), `application/use_cases/restore_data/` (`RestoreCondominiumData` e `InitializeCondominiumData`) orquestra a restauração/inicialização, e `infrastructure/persistence/` implementa o adaptador usando **SQLAlchemy 2.0 ORM** + **Alembic** para migrations, reservando SQL puro apenas para casos necessários do SQLite (pragmas de conexão e `BEGIN IMMEDIATE`).

`connection.py` cria uma `Engine` síncrona do SQLAlchemy para o `condominium.db` com listener de conexão (`event.listen(engine, "connect", ...)`), executando os pragmas obrigatórios:

```sql
PRAGMA journal_mode = WAL;    -- leitores não bloqueiam o escritor
PRAGMA busy_timeout = 5000;   -- espera o lock em vez de falhar na hora
PRAGMA foreign_keys = ON;
```

e oferece o gerenciador `session_scope(db_path, immediate=True)`, que inicia a transação com `BEGIN IMMEDIATE` via driver (`conn.exec_driver_sql("BEGIN IMMEDIATE")`) para pegar o lock de escrita no início (detalhe em [03](03-g5-exclusividade.md)), evitando `SQLITE_BUSY` sob disputa.

Por que SQLAlchemy síncrono no `condominium.db`: reaproveita a dependência `sqlalchemy` já exigida pelo ADK, mantém operações de banco em microssegundos e código simples; as chamadas pesadas da requisição são ao modelo, não ao banco.

### Modelos ORM (`models.py`) e Migrations (`migrations/` — Alembic)

Os modelos declarativos SQLAlchemy 2.0 (`Base`, `Apartment`, `Area`, `Reservation`, `Visitor`, `IssuedCode`) mapeiam as tabelas internas do banco (`apartments`, `areas`, `reservations`, `visitors`, `issued_codes`), incluindo:

- `CheckConstraint("status IN ('active', 'cancelled')")` em `reservations`;
- **Garantia 5:** índice único parcial `Index("ux_active_reservation", "area", "date", unique=True, sqlite_where=text("status = 'active'"))`;
- `UniqueConstraint("apartment", "name", "date")` em `visitors` (autorizar 2x é idempotente);
- Tabela `issued_codes` (chave primária `code`) preservada entre restaurações (G3-06).

O esquema é criado e evoluído exclusivamente por **migrations Alembic** (`src/aurora/infrastructure/persistence/migrations/`, empacotadas dentro do pacote `aurora` para funcionar igualmente em `uv run` e no container Docker). A função `run_migrations(db_path)` executa `alembic.command.upgrade(..., "head")` de forma idempotente.

### Dicionário de dados

Nomes do banco são código, portanto em inglês. O português fica só no contrato externo (`dados/*.json` e JSON da API): `seed_loader.py` traduz na entrada e `interfaces/http/schemas.py` na saída.

| Tabela | Colunas (chave em `dados/` ou na API) |
| --- | --- |
| `apartments` | `number` PK (`numero`), `resident` (`morador`) |
| `areas` | `id` PK, `name` (`nome`), `fee` (`taxa`) |
| `reservations` | `code` PK (`codigo`), `apartment` FK (`apartamento`), `area` FK, `date` (`data`), `status` (`active` ou `cancelled`), `created_at`, `cancelled_at` |
| `visitors` | `id` PK, `apartment` FK (`apartamento`), `name` (`nome`), `date` (`data`), `authorized_at` |
| `issued_codes` | `code` PK, `issued_at` |

Índice e constraints: `ux_active_reservation`, `ck_reservations_status`, `uq_visitors_apartment_name_date`. O teste `test_database_schema_uses_english_identifiers` falha se uma tabela ou coluna fugir desta lista.

**Correção da Onda 1.** A primeira versão do esquema usava nomes em português: a regra antiga pedia tabelas em português, mudou para inglês antes da implementação, e este documento não foi atualizado. A migration `0001_initial_schema` foi reescrita no lugar, porque não há ambiente em produção. Os arquivos e variáveis também mudaram de nome, então os bancos antigos não são reabertos: `condominio.db` e `sessoes.db` ficam órfãos, a API cria `condominium.db` e `sessions.db`, e **as sessões antigas deixam de aparecer**. Um `.env` que defina `CONDOMINIO_DB` ou `SESSOES_DB` é ignorado; renomeie para `CONDOMINIUM_DB` e `SESSIONS_DB` **e troque também o valor**: o caminho não pode apontar para o arquivo antigo (a migration mantém o mesmo id, então o Alembic não o atualiza e a restauração falha com `no such table: apartments`).

Reconstrua a imagem (`docker compose build`) para ela não usar o código antigo. Apagar os arquivos órfãos é opcional.

### Carga e restauração (`application/use_cases/restore_data/` + `infrastructure/persistence/seed_loader.py`)

`RestoreCondominiumData.execute()` (delegando a `repository.restore_from_seed()`) executa `run_migrations(db_path)` e, numa única transação `BEGIN IMMEDIATE` via SQLAlchemy ORM:

1. faz upsert de `apartments` e `areas` a partir de `dados/` (`sqlalchemy.dialects.sqlite.insert(...).on_conflict_do_update(...)`);
2. limpa `reservations` e `visitors` (`session.execute(delete(Reservation))`, `session.execute(delete(Visitor))`);
3. insere `dados/reservas.json` (status `active`) e `dados/visitantes.json` via ORM;
4. faz `on_conflict_do_nothing()` em `issued_codes` com os códigos da carga.

`issued_codes` **não** é limpa: ela guarda os códigos de antes da restauração (G3-06).

| Momento | Comportamento |
| --- | --- |
| Subida da API (`lifespan`) | Se `CONDOMINIUM_DB` não existe: `InitializeCondominiumData.execute()` (migrations + carga inicial). Se existe: só roda `run_migrations()` (upgrade idempotente até `head`). Nunca recarrega dados |
| `aurora-restaurar` (`docker compose run --rm api aurora-restaurar` ou `uv run aurora-restaurar`) | Sempre `RestoreCondominiumData.execute()`. Não toca em `SESSIONS_DB` (decisão de 08/12) |

`var/` é criado se não existir. Recomendação no README: restaurar com a API parada (a transação torna seguro, mas sessões abertas podem citar reservas que deixaram de existir).

### Onde os arquivos moram

| Execução | Caminho | Persistência |
| --- | --- | --- |
| Docker Compose (oficial) | `/app/var/` no volume nomeado `aurora-var` | Sobrevive a parar, recriar o container e reconstruir a imagem. Só `docker compose down -v` apaga |
| `uv run` (desenvolvimento) | `var/` do diretório de trabalho | Arquivos locais, fora do Git |
| Kubernetes (futuro) | `/app/var/` num `PersistentVolumeClaim` `ReadWriteOnce` em disco de bloco | Sobrevive à troca do pod; uma réplica só |

Os dois modos não compartilham bancos: o container nunca monta o `var/` do host (bind mount quebra o WAL no Docker Desktop do macOS). Rodar os dois ao mesmo tempo não corrompe nada, mas são condomínios diferentes.

### Sessões (`src/aurora/infrastructure/adk/session_service.py`)

- `DatabaseSessionService` com `sqlite+aiosqlite:///<SESSIONS_DB>` (requer `google-adk[db]==2.2.0`, `sqlalchemy[asyncio]` e `aiosqlite`).
- WAL ligado via `sqlite3` antes do ADK abrir o arquivo (o modo WAL fica gravado no arquivo) e `connect_args={"timeout": 5}` repassado ao engine pelo `DatabaseSessionService(db_url=..., connect_args={"timeout": 5})` (confirmado no spike S-8 sem `database is locked`). Motivo: no passo 14 duas sessões gravam eventos ao mesmo tempo, e um `database is locked` vira erro 500.
- Uma instância de `Runner` e de `App` por processo (um processo por container, uma réplica), criada no `lifespan`. Nada de estado da conversa em memória: tudo que importa está nos dois arquivos do volume.

## Tarefas

| ID | Onda | Tarefa |
| --- | --- | --- |
| T-G3-01 | 1 | `connection.py` com Engine SQLAlchemy, pragmas (WAL, busy_timeout, foreign_keys) e `session_scope(immediate=True)` |
| T-G3-02 | 1 | `models.py` (SQLAlchemy 2.0 ORM) + migration inicial Alembic em `src/aurora/infrastructure/persistence/migrations/` e `run_migrations()` |
| T-G3-03 | 1 | `application/use_cases/restore_data/` (`RestoreCondominiumData`, `InitializeCondominiumData`) + `seed_loader.py` via ORM |
| T-G3-04 | 1 | `aurora-restaurar` no `cli.py` |
| T-G3-05 | 1 | Inicialização no `lifespan` (migrations + carga só se o banco não existir) |
| T-G3-06 | 1 | Serviço de sessão com WAL e tempo de espera (usa a saída do spike) |
| T-G3-07 | 4 | Teste de reinício: anotar nº de eventos, parar com Ctrl+C no `docker compose up`, subir com o mesmo comando, comparar, mandar mensagem, conferir rotas de verificação (passo 13). Repetir recriando o container (`docker compose down` sem `-v` + `up`) para provar que o estado está no volume |

## Critério de pronto

- Restaurar duas vezes seguidas dá o mesmo estado; subir com banco existente não muda nada.
- Passo 1 do avaliador passa (Onda 1); passo 13 passa (Onda 4), pelo Docker Compose.
- Recriar o container mantém sessões, eventos, reservas e visitantes; `PRAGMA journal_mode` devolve `wal` dentro do container.
- Uma reserva criada, restaurar, nova reserva: o código novo é diferente do anterior.
