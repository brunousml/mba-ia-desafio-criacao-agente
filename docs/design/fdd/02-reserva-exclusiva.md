# FDD 02 — Reserva exclusiva (Garantia 5)

| | |
| --- | --- |
| Status | Atualizado pós-spike (08/12/2026) — pendente apenas confirmação final com Gemini |
| Garantia | G5 — dois moradores, uma reserva; regras de negócio 1 e 5 |
| Requisitos EARS e tarefas | [design/03](../03-g5-exclusividade.md) (G5-01 a G5-05) |
| HLD | §4.4 Disputa pela mesma data, §5 Banco do condomínio, §8 ameaça A6 |
| Passos do avaliador | 13 (códigos distintos), 14 (disputa), 15 (exclusividade na gravação) |
| Depende de | [FDD 01](01-isolamento-apartamento.md) (apartamento vem da sessão) |
| Usada por | [FDD 03](03-confirmacao-acoes.md) (gravação depois da aprovação) |

---

## 1. Contexto e motivação técnica

O padrão "conferir e depois gravar" (*check-then-act*) tem uma janela de corrida: entre a conferência e a gravação, outra requisição pode gravar. No passo 14 essa janela é enorme: as duas sessões conferem a agenda no **pedido**, ganham uma confirmação pendente cada, e só gravam na **aprovação**, que chega ao mesmo tempo.

Por isso a regra "uma reserva ativa por área e data" precisa morar no ponto onde a gravação acontece: no banco. O SQLite oferece isso com um **índice único parcial** (um índice único que só considera as linhas que atendem a um `WHERE`).

Dois detalhes do SQLite que mudam o desenho:

- **Lock de escrita.** O SQLite tem um escritor por vez por arquivo. Uma transação comum (`BEGIN`, chamada *deferred*) começa como leitora e tenta virar escritora no primeiro `INSERT`. Se outra conexão já escreve, essa promoção pode falhar na hora com `SQLITE_BUSY`, sem respeitar o tempo de espera, para evitar deadlock. `BEGIN IMMEDIATE` pega o lock de escrita **no início**, e aí o `busy_timeout` funciona: a segunda transação espera a primeira terminar.
- **Dois arquivos.** As duas aprovações também gravam eventos ao mesmo tempo no `sessions.db` (do ADK). Um `database is locked` ali vira erro 500, mesmo com o banco do condomínio perfeito.

## 2. Objetivos técnicos

| # | Objetivo | Medida |
| --- | --- | --- |
| O1 | **Invariante no armazenamento** | Em nenhum instante existem duas linhas `status = 'active'` com a mesma `(area, date)`, nem por inserção manual |
| O2 | **Perder a disputa é resultado normal** | As duas aprovações respondem `200`; a perdedora recebe "Data indisponível para esta área." |
| O3 | **Só a violação esperada vira "indisponível"** | Qualquer outra violação de integridade sobe como erro (é bug) |
| O4 | **Código nunca se repete** | Nenhum código novo repete outro já emitido, inclusive de reserva cancelada ou apagada pela restauração |
| O5 | **Espera limitada** | Uma gravação espera no máximo 5 s pelo lock antes de desistir |
| O6 | **Cancelar libera a data sem apagar a linha** | Depois de cancelar, a mesma área e data podem ser reservadas de novo |

## 3. Escopo e exclusões

**Entra**

- Índice `ux_active_reservation` e tabela `issued_codes` no esquema.
- Funções do repositório: `criar_reserva`, `cancelar_reserva`, `area_livre`, `listar_reservas`, `_emitir_codigo`.
- `transacao(immediate=True)` em `infrastructure/persistence/connection.py` (no código, `session_scope(engine, immediate=True)`).
- Conversão da violação do índice em resultado de negócio.
- WAL e tempo de espera também no `sessions.db`.

**Fica de fora**

- **Bloquear a data durante a pendência** (pré-reserva). Não reservamos nada no pedido: a primeira aprovação vence. Bloquear exigiria expirar pendências abandonadas, o que o enunciado não pede.
- Lock distribuído e vários processos ou réplicas da API. O índice continua valendo entre processos do mesmo container ou nó (o lock do SQLite é de arquivo), mas as travas por sessão da API não ([FDD 04](04-api-http.md)). No Kubernetes, uma réplica até a troca por Postgres ([HLD §7](../hld.md#7-escalabilidade)).
- Postgres. O mesmo índice parcial existe lá (`CREATE UNIQUE INDEX ... WHERE status = 'active'`) e seria a troca em produção.
- Regras de antecedência, datas passadas e horário (fora do escopo do enunciado).

## 4. Fluxos detalhados e diagramas

### 4.1 Disputa no passo 14

```mermaid
sequenceDiagram
    participant A1 as Aprovação S3 (101)
    participant A2 as Aprovação S4 (201)
    participant DB as condominium.db

    par
        A1->>DB: BEGIN IMMEDIATE (pega o lock)
    and
        A2->>DB: BEGIN IMMEDIATE (espera, até 5 s)
    end
    A1->>DB: INSERT issued_codes (RSV-7KQ2MX)
    A1->>DB: INSERT reservations (101, salao, 2030-05-11, active)
    A1->>DB: COMMIT (libera o lock)
    Note over A2: entra agora
    A2->>DB: INSERT issued_codes (RSV-P3H8ZA)
    A2->>DB: INSERT reservations (201, salao, 2030-05-11, active)
    DB-->>A2: IntegrityError: UNIQUE reservations.area, reservations.date
    A2->>DB: ROLLBACK (o código RSV-P3H8ZA também volta)
    Note over A2: repositório devolve Indisponivel<br/>→ tool devolve DATA_INDISPONIVEL → 200
```

### 4.2 Onde as transações rodam (e por que isso ajuda)

As funções do repositório são **síncronas** e fazem a transação inteira (`BEGIN IMMEDIATE` → `COMMIT`) numa chamada só, sem `await` no meio. Daí:

- Se o ADK executa tools síncronas **no loop de eventos**, duas transações do mesmo processo nunca se intercalam: uma termina antes da outra começar. O índice e o `BEGIN IMMEDIATE` continuam lá para o caso de outro processo (por exemplo, `aurora-restaurar` rodando junto).
- Se o ADK executa tools síncronas **numa thread separada**, as transações podem disputar o lock de verdade, e o `BEGIN IMMEDIATE` com `busy_timeout` resolve.

Confirmado no spike (ADK 2.2.0, `function_tool.py:295-298` e log de `thread_name`): tools síncronas rodam **diretamente no loop de eventos (`MainThread`)**, sem `to_thread`. O desenho continua protegido por `BEGIN IMMEDIATE` e índice único para acessos multi-processo, e o teste T-G5-03 usa threads de propósito para exercitar o pior caso.

Já o `sessions.db` é acessado de forma assíncrona (`aiosqlite`), então as duas aprovações gravam eventos de forma realmente concorrente. É ali que WAL e tempo de espera são indispensáveis.

### 4.3 Criação de uma reserva

```mermaid
flowchart TD
    A["criar_reserva(apartamento, area, data)"] --> B["BEGIN IMMEDIATE<br/>(espera até 5 s)"]
    B -->|timeout| T["OperationalError: database is locked<br/>→ sobe como TemporariamenteIndisponivel"]
    B --> C["_emitir_codigo(cx)"]
    C -->|5 colisões seguidas| U["RuntimeError (bug ou alfabeto pequeno)"]
    C --> D["INSERT INTO reservations"]
    D -->|ok| E["COMMIT → Reserva(codigo, area, data)"]
    D -->|IntegrityError| F{"SQLITE_CONSTRAINT_UNIQUE<br/>em reservations.area, reservations.date?"}
    F -->|sim| G["ROLLBACK → Indisponivel()"]
    F -->|não| H["ROLLBACK → re-raise (bug)"]
```

### 4.4 Ciclo de vida de uma reserva

```mermaid
stateDiagram-v2
    [*] --> active: criar_reserva
    active --> cancelled: cancelar_reserva (só o apartamento dono)
    cancelled --> [*]: restauração (DELETE)
    active --> [*]: restauração (DELETE)
```

O código emitido continua em `issued_codes` mesmo depois que a linha some na restauração.

## 5. Contratos públicos

Esta feature não expõe rota HTTP própria. Os contratos são o **esquema**, as **funções do repositório** (usadas pelas tools e pelas rotas de verificação) e o **resultado das tools** que gravam.

### 5.1 Esquema (equivalente SQL de `infrastructure/persistence/models.py` e das migrations)

```sql
CREATE TABLE reservations (
  code         TEXT PRIMARY KEY,
  apartment    TEXT NOT NULL REFERENCES apartments(number),
  area         TEXT NOT NULL REFERENCES areas(id),
  date         TEXT NOT NULL,                 -- YYYY-MM-DD
  status       TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cancelled')),
  created_at   TEXT NOT NULL DEFAULT (datetime('now')),
  cancelled_at TEXT
);

-- G5: at most one ACTIVE reservation per area and date
CREATE UNIQUE INDEX ux_active_reservation
  ON reservations(area, date) WHERE status = 'active';

-- Rule 5: codes are never reused, not even after a restore
CREATE TABLE issued_codes (
  code      TEXT PRIMARY KEY,
  issued_at TEXT NOT NULL DEFAULT (datetime('now'))
);
```

Esquema completo em [design/02](../02-g3-persistencia.md).

### 5.2 Repositório (`src/aurora/infrastructure/persistence/repository.py`)

Entidades em `src/aurora/domain/entities/` (`reservation.py`, `unavailable.py`), exceção em `src/aurora/domain/exceptions/database_lock_timeout_error.py` e contrato em `src/aurora/domain/ports/condominium_repository.py`:

```python
@dataclass(frozen=True)
class Reservation:
    code: str
    apartment: str
    area: str
    date: str
    status: str = "active"

@dataclass(frozen=True)
class Unavailable:
    """A área já tem reserva ativa nessa data. Não diz de quem."""

class DatabaseLockTimeoutError(AuroraDomainError):
    """O lock do banco não saiu dentro do busy_timeout."""

# Métodos em CondominiumRepository / SqlAlchemyCondominiumRepository:
def create_reservation(self, apartment: str, area: str, date: str) -> Reservation | Unavailable: ...
def cancel_reservation(self, apartment: str, area: str, date: str) -> bool: ...  # True se cancelou
def is_area_available(self, area: str, date: str) -> bool: ...                   # leitura, sem lock de escrita
def list_active_reservations(self, apartment: str) -> list[Reservation]: ...     # só ativas, ordem (date, code)
```

Regras do contrato:

- `apartment` sempre vem de `get_session_apartment` ([FDD 01](01-isolamento-apartamento.md)) ou do caminho da rota de verificação. Nunca do modelo.
- `Unavailable` não carrega código, apartamento nem morador da reserva existente.
- `is_area_available` é só uma pré-checagem para não incomodar o morador; ela **não** garante nada.

### 5.3 Formato do código

`RSV-` + 6 caracteres de `23456789ABCDEFGHJKMNPQRSTUVWXYZ` (31 símbolos, sem `0`, `O`, `1`, `I`, `L`), gerados com `secrets.choice`. São cerca de 887 milhões de combinações; a unicidade não depende disso, e sim da chave primária de `issued_codes`.

Os códigos da semente (`RSV-1377`, `RSV-4821`, `RSV-2950`) entram em `issued_codes` na carga.

### 5.4 Resultado para o modelo

| Retorno do repositório | Resultado da tool `reserve_area` |
| --- | --- |
| `Reservation` | `{"status": "created", "code": "RSV-7KQ2MX", "area": "salao-de-festas", "date": "2030-05-11"}` |
| `Unavailable` | `{"status": "unavailable", "area": "salao-de-festas", "date": "2030-05-11", "message": "Data indisponível para esta área."}` |
| `DatabaseLockTimeoutError` | `{"status": "temporary_error", "message": "Não consegui concluir agora. Tente de novo em instantes."}` |

## 6. Configurações e opções

| Opção | Onde | Valor | Por quê |
| --- | --- | --- | --- |
| `CONDOMINIUM_DB` | `.env` | `var/condominium.db` | Caminho do arquivo |
| `SESSIONS_DB` | `.env` | `var/sessions.db` | Caminho do arquivo do ADK |
| Abertura da conexão | `infrastructure/persistence/connection.py` | `create_engine(..., connect_args={"timeout": 5.0})` e `isolation_level = None` no evento `connect` | `isolation_level=None` desliga o `BEGIN` implícito do módulo `sqlite3`, para o código emitir `BEGIN IMMEDIATE` explicitamente; `timeout` define o `busy_timeout` |
| `PRAGMA journal_mode` | nos dois bancos | `WAL` | Leitores não bloqueiam o escritor. Fica gravado no arquivo |
| `PRAGMA busy_timeout` | nos dois bancos | `5000` | Espera o lock em vez de falhar na hora |
| `PRAGMA foreign_keys` | `condominium.db` | `ON` | Desligado por padrão no SQLite |
| Tamanho do código | `repository.py` | 6 | — |
| Tentativas de código | `repository.py` | 5 | Colisão é quase impossível; o limite evita laço infinito |

`sessions.db`: o WAL é ligado via `sqlite3` antes de o ADK abrir o arquivo (o modo fica gravado nele). Confirmado no spike (ADK 2.2.0, `database_session_service.py:208-221` + S-8): `DatabaseSessionService(db_url=..., connect_args={"timeout": 5})` repassa `connect_args` diretamente ao `create_async_engine` do SQLAlchemy.

Validação recomendada: na subida, conferir que `PRAGMA journal_mode` devolve `wal` nos dois arquivos e logar `WARNING` se não (por exemplo, banco num sistema de arquivos de rede, onde o WAL não funciona).

## 7. Erros, exceções e fallbacks

| Situação | Onde é tratada | Resultado | HTTP |
| --- | --- | --- | --- |
| Perdeu a disputa (índice recusou) | Repositório | `Indisponivel` → `DATA_INDISPONIVEL` | `200` |
| Data ocupada já no pedido | Pré-checagem `area_livre` na tool | `unavailable`, sem confirmação ([FDD 03](03-confirmacao-acoes.md)) | `200` |
| Lock não saiu em 5 s (`database is locked`) | Repositório → tool | `temporary_error` ao modelo; log `WARNING` | `200` |
| Outra `IntegrityError` (chave estrangeira, `CHECK`) | Repositório re-lança | Bug: sobe | `500` |
| 5 colisões de código seguidas | Repositório | `RuntimeError` | `500` |
| `database is locked` no `sessions.db` | Não tratado no código: evitado pela configuração (WAL + espera) | Se acontecer, é falha de configuração | `500` |
| Cancelar reserva inexistente ou de outro apartamento | Repositório devolve `False` | `NAO_ENCONTREI_RESERVA` ([FDD 01](01-isolamento-apartamento.md)) | `200` |

Como reconhecer a violação esperada sem depender só do texto da mensagem (Python 3.11+ expõe o código de erro do SQLite):

```python
def _e_violacao_reserva_ativa(e: sqlite3.IntegrityError) -> bool:
    return (e.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE"
            and "reservations.area, reservations.date" in str(e))
```

**Atomicidade:** a emissão do código e a inserção da reserva estão na mesma transação. Se a reserva é recusada, o código também volta (não fica "emitido" sem reserva). Cancelar é um `UPDATE` único, sem transação longa.

**Fallback:** não há retry automático da gravação. Quem perdeu a disputa perdeu de verdade; tentar de novo daria o mesmo resultado.

## 8. Observabilidade

**Logs:**

| Evento | Campos | Nível |
| --- | --- | --- |
| `reservation.created` | `code`, `area`, `date`, `apartment`, `lock_wait_ms` | INFO |
| `reservation.contention_lost` | `area`, `date`, `apartment`, `lock_wait_ms` | INFO |
| `reservation.cancelled` | `area`, `date`, `apartment` | INFO |
| `db.lock_timeout` | `database`, `operation` | WARNING |
| `db.unexpected_integrity_error` | `database`, `error` (sem valores das colunas) | ERROR |
| `db.wal_disabled` | `database`, `journal_mode` | WARNING |

`lock_wait_ms` mede o tempo entre pedir o `BEGIN IMMEDIATE` e obter o lock. No passo 14 ele deve aparecer maior que zero numa das duas aprovações, se as transações rodarem em threads.

**Métricas** (proposta para produção): `aurora_reserva_disputa_perdida_total`, `aurora_db_lock_timeout_total{banco}`, histograma `aurora_db_espera_lock_ms`. Alerta para qualquer `db.unexpected_integrity_error`: indica bug, não disputa.

**Tracing:** span `aurora.db.criar_reserva` com atributos `aurora.area`, `aurora.data`, `aurora.resultado` (`created` | `unavailable`) e `aurora.espera_lock_ms`.

**Dados sensíveis:** os logs não registram o nome do morador. Código, área, data e apartamento são dados operacionais.

## 9. Dependências e compatibilidade

| Dependência | Uso | Versão |
| --- | --- | --- |
| `sqlite3` (biblioteca padrão) | Banco do condomínio | Python 3.12+ (já traz `sqlite_errorname`, que entrou na 3.11) |
| SQLite embutido no Python | Índice parcial (desde SQLite 3.8.0) e WAL | O que vem com o Python 3.12 atende |
| `aiosqlite` + `sqlalchemy[asyncio]` | `DatabaseSessionService` em SQLite | `google-adk[db]==2.2.0` + `sqlalchemy[asyncio]` (`greenlet`) + `aiosqlite` |
| [FDD 01](01-isolamento-apartamento.md) | Apartamento da sessão | — |

Compatibilidade: container Linux com o banco num volume nomeado do Docker (ou, fora do container, macOS e Linux em disco local). **Não usar** o banco em sistema de arquivos de rede ou compartilhado (NFS, SMB, pastas sincronizadas, bind mount do host no Docker Desktop do macOS e, no Kubernetes, PVC sobre NFS, EFS ou Azure Files): o WAL depende de memória compartilhada entre processos e não funciona nesses ambientes. No Kubernetes, PVC `ReadWriteOnce` em disco de bloco.

## 10. Critérios de aceitação técnicos

- [x] Inserir à mão uma segunda reserva `active` para a mesma área e data no SQLite é recusado pelo índice.
- [x] Teste do repositório com **threads**: 2 (e depois 10) threads chamando `create_reservation` para a mesma área e data → exatamente uma `Reservation`, o resto `Unavailable`, uma linha ativa. Roda 100 vezes seguidas sem falha nem `database is locked`.
- [x] Cancelar e reservar de novo a mesma área e data funciona; a nova reserva tem código diferente.
- [x] Criar reserva, rodar `aurora-restaurar`, criar outra: o código novo não repete nenhum anterior.
- [x] Uma `IntegrityError` de chave estrangeira (apartamento inexistente passado direto ao repositório) **não** vira `Unavailable`.
- [x] `PRAGMA journal_mode` devolve `wal` nos dois arquivos depois da subida.
- [ ] Passo 14 pela API: duas aprovações com `asyncio.gather`, dois `200`, soma de reservas do salão em 2030-05-11 entre 101 e 201 igual a 1, sem erro no log.

## 11. Riscos e mitigação

| Risco | Impacto | Mitigação |
| --- | --- | --- |
| `database is locked` no `sessions.db` durante a disputa | `500` no passo 14 | WAL + tempo de espera no engine do ADK; cenário S-8 do spike |
| Texto da mensagem de `IntegrityError` muda entre versões do SQLite | Disputa vira `500` | Checagem pelo `sqlite_errorname` + teste que força a violação; o teste quebra se o texto mudar |
| Tool síncrona esperando lock bloqueia o loop de eventos | Até 5 s de latência para todas as sessões | Só acontece com outro processo segurando o lock (restauração); README recomenda restaurar com a API parada |
| Morador ganha pendência e perde a disputa na aprovação | Experiência ruim, mas correta | Mensagem clara; fora do escopo bloquear a data na pendência |
| Banco em pasta sincronizada, de rede ou bind mount do host | WAL inativo, locks imprevisíveis | Volume nomeado no `../../../docker-compose.yaml` (nunca `./var`); PVC em disco de bloco no Kubernetes; log `db.wal_disabled` na subida |

## 12. Anexos e referências

- Enunciado (`README.md`): Requisito 6, regras de negócio 1 e 5, passos 13, 14 e 15.
- [HLD](../hld.md) §4.4, §5 e ADR 002.
- [design/03](../03-g5-exclusividade.md) (requisitos e tarefas) e [design/02](../02-g3-persistencia.md) (esquema completo, carga e restauração).
- Documentação do SQLite: *Partial Indexes*, *Write-Ahead Logging*, *BEGIN TRANSACTION* (deferred × immediate) e `busy_timeout`.
- Documentação do Python: módulo `sqlite3` (`isolation_level`, `timeout`, `sqlite_errorname`).
