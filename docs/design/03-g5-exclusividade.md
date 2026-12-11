# 03 — Garantia 5: dois moradores, uma reserva

> **Status:** Onda 1 — ✅ concluída · Onda 2 — ✅ concluída · Onda 4 — ✅ concluída.

| | |
| --- | --- |
| Requisito | Req. 6 (Garantia 5) e regras de negócio 1 e 5 |
| Onda | 1 (índice no esquema), 2 (gravação no repositório), 4 (disputa real pela API) |
| Depende de | [02 G3](02-g3-persistencia.md) (esquema e conexão) |
| Habilita | tool `reservar_area` em [06](06-g1-confirmacao.md) |
| Passos do avaliador | 14 (disputa), 15 (exclusividade no instante da gravação) |
| Feature Design Doc | [fdd/02-reserva-exclusiva.md](fdd/02-reserva-exclusiva.md): dono dos contratos, fluxos, erros e observabilidade desta feature |

## Requisitos (EARS)

- **G5-01** O sistema NÃO DEVE permitir, em nenhum momento, duas reservas com status `active` para a mesma área e data. A regra DEVE valer no banco, no instante da gravação.
- **G5-02** QUANDO duas aprovações simultâneas disputarem a mesma área e data, o sistema DEVE gravar exatamente uma e responder `200` nas duas.
- **G5-03** QUANDO a gravação violar a exclusividade, a tool DEVE devolver um resultado normal de "data indisponível", sem código e sem apartamento da outra reserva.
- **G5-04** QUANDO uma reserva for criada, o sistema DEVE gerar um código que nunca repita outro código emitido, inclusive de reserva cancelada.
- **G5-05** Uma data liberada por cancelamento DEVE poder ser reservada de novo.

## Design

### Por que conferir antes não basta

A tool confere a agenda antes de pedir confirmação (para recusar data ocupada sem incomodar o morador). Mas entre essa conferência e a aprovação passam segundos ou minutos: no passo 14, as duas sessões veem a data livre e as duas ganham pendência. Quem decide é a gravação.

### A regra no banco (ORM + Migration Alembic)

Definida no modelo `ReservationModel` (`src/aurora/infrastructure/persistence/models.py`) e aplicada na migration inicial do Alembic:

```python
Index("ux_active_reservation", "area", "date", unique=True, sqlite_where=text("status = 'active'"))
```

- Índice **parcial**: reservas canceladas ficam fora dele, então cancelar libera a data (G5-05) sem apagar a linha.
- O SQLite garante a unicidade dentro da transação de escrita, sem depender de ninguém conferir antes.

### Gravação (`src/aurora/infrastructure/persistence/repository.py`)

```python
def create_reservation(self, apartment: str, area: str, date: str) -> Reservation | Unavailable:
    with session_scope(self._get_engine(), immediate=True) as session:  # BEGIN IMMEDIATE
        code = self._issue_code(session)                                # gera RSV-XXXXXX, insere em issued_codes com retry em colisão
        try:
            session.add(ReservationModel(code=code, apartment=apartment, area=area, date=date, status="active"))
            session.flush()
        except IntegrityError as exc:
            if not _is_active_reservation_conflict(exc):
                raise                                              # outra violação é bug, não disputa
            session.rollback()
            return Unavailable()
    return Reservation(code=code, apartment=apartment, area=area, date=date, status="active")
```

- `BEGIN IMMEDIATE`: o lock de escrita é pego no início da transação (SQL puro necessário no SQLite). A segunda gravação espera (`busy_timeout`) em vez de receber `SQLITE_BUSY` ao tentar promover um lock de leitura. Quando entra, o índice recusa.
- Só a violação do índice `(area, date)` vira `Unavailable`; qualquer outra (chave estrangeira, por exemplo) é erro de programação e deve aparecer.
- Código: `RSV-` + 6 caracteres aleatórios (`secrets`, alfabeto sem ambíguos). Inserir em `issued_codes` (chave primária) garante G5-04; colisão gera outro, até 5 tentativas.

### Do banco até o `200`

| Camada | O que garante |
| --- | --- |
| Banco (migration Alembic) | Só uma linha ativa (G5-01) |
| Repositório (SQLAlchemy ORM) | Violação vira `Unavailable`, não exceção (G5-03) |
| Tool `reserve_area` | Devolve `{"status": "unavailable", "message": "Data indisponível para esta área."}` ao modelo |
| SQLite de sessões | WAL + tempo de espera: as duas aprovações gravam eventos sem `database is locked` ([02](02-g3-persistencia.md)) |
| API | Nenhuma exceção de negócio vira 500 ([08](08-r7-api.md)) |

### Cancelamento

Via `update(Reservation)` no SQLAlchemy ORM filtrando `apartment`, `area`, `date` e `status == 'active'`, atualizando `status = 'cancelled'` e `cancelled_at = func.datetime('now')`.

O filtro por apartamento é a Garantia 2 ([05](05-g2-sessao-apartamento.md)); `rowcount == 0` vira "não encontrei reserva sua".

## Tarefas

| ID | Onda | Tarefa |
| --- | --- | --- |
| T-G5-01 | 1 | Índice único parcial no esquema (junto com T-G3-02) |
| T-G5-02 | 2 | `create_reservation`, `cancel_reservation`, `is_area_available`, `_issue_code` no repositório |
| T-G5-03 | 2 | Teste do repositório: duas threads gravando a mesma área e data → uma `Reservation`, uma `Unavailable`, uma linha ativa |
| T-G5-04 | 4 | Passo 14 no script: duas sessões, duas pendências, duas aprovações com `asyncio.gather`, dois `200`, soma = 1 |

## Critério de pronto

- T-G5-03 passa 100 vezes seguidas.
- Passo 14 do avaliador passa pela API.
- Inserir à mão uma segunda reserva ativa no SQLite é recusado pelo índice.
