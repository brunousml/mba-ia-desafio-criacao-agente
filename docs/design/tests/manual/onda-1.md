# Validação manual — Onda 1 (dados e conhecimento)

Sequências HTTP prontas: [`onda-1-inicial.http`](onda-1-inicial.http) e [`onda-1-leitura-direta.http`](onda-1-leitura-direta.http) (ver [roteiro HTTP](README.md#roteiro-http)).

Faça antes a [preparação](README.md#preparação). A busca do regulamento é validada pela tool, em [Onda 2](onda-2.md#g4--regulamento).

## Subir a API

No **terminal A** (deixe rodando):

```bash
uv run aurora-api
```

Os comandos abaixo vão no **terminal B**.

## Passos

### [ ] M1-01 — Saúde

```bash
curl -i localhost:8000/saude
```

Esperado: `200` e `{"status":"ok"}`.

### [ ] M1-02 — Rotas de verificação

```bash
curl -s localhost:8000/apartamentos/101/reservas
curl -s localhost:8000/apartamentos/302/visitantes
curl -s localhost:8000/apartamentos/201/reservas
curl -i localhost:8000/apartamentos/999/reservas
```

Esperado, na ordem:

```json
[{"codigo":"RSV-1377","area":"quadra","data":"2030-03-09"}]
[{"nome":"Marina Duarte","data":"2030-03-16"}]
[{"codigo":"RSV-2950","area":"churrasqueira","data":"2030-03-23"}]
```

O apartamento `999` responde `200` com `[]`.

### [ ] M1-03 — WAL, índice e migration

```bash
sqlite3 $CONDOMINIUM_DB 'PRAGMA journal_mode'
sqlite3 $SESSIONS_DB 'PRAGMA journal_mode'
sqlite3 $CONDOMINIUM_DB "SELECT name FROM sqlite_master WHERE name IN ('ux_active_reservation','alembic_version')"
```

Esperado: `wal`, `wal` e os dois nomes.

### [ ] M1-04 — Uma reserva ativa por área e data (G5)

A quadra em 2030-03-09 já está reservada pelo 101:

```bash
sqlite3 $CONDOMINIUM_DB "INSERT INTO reservations(code,apartment,area,date) VALUES('RSV-MANUAL','102','quadra','2030-03-09')"
```

Esperado: `UNIQUE constraint failed: reservations.area, reservations.date`.

### [ ] M1-05 — Leitura direta do banco

Com a API ainda rodando, insira em uma data livre:

```bash
sqlite3 $CONDOMINIUM_DB "INSERT INTO reservations(code,apartment,area,date) VALUES('RSV-MANUAL','102','quadra','2030-05-01')"
curl -s localhost:8000/apartamentos/102/reservas
```

Esperado: `RSV-MANUAL` aparece sem reiniciar.

### [ ] M1-06 — Persistência no reinício e restauração (G3)

1. No terminal A, `Ctrl+C` e suba a API de novo.
2. `curl -s localhost:8000/apartamentos/102/reservas` → `RSV-MANUAL` continua lá.
3. Restaure e leia outra vez:

```bash
uv run aurora-restaurar
curl -s localhost:8000/apartamentos/102/reservas                   # []
curl -s localhost:8000/apartamentos/101/reservas                   # só RSV-1377
sqlite3 $CONDOMINIUM_DB 'SELECT code FROM issued_codes'       # contém os 3 códigos da carga
```

### [ ] M1-07 — Passo 1 do avaliador

Pare a API (`Ctrl+C`) antes:

```bash
uv run python scripts/evaluator.py --until 1 --mode local
```

Esperado: `Avaliador concluído com sucesso.`

### [ ] M1-08 — Container (no host, exige Docker e `.env`)

```bash
./scripts/container-tests.sh CT-01 CT-02
uv run python scripts/evaluator.py --until 1
```

Esperado: nenhuma linha `FALHA` e o avaliador com sucesso. Os dois usam o volume `aurora-var` e **restauram** reservas e visitantes nele.
