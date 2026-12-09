# Testes da Onda 1 — Dados e conhecimento

> **Status:** Onda 1 — ✅ concluída e mergeada em `main` (`d044089`): 72/72 testes verdes via `./scripts/ci/all.sh` (`static`: 2, `unit`: 63, `integration`: 4, `api`: 3) e `CT-01`/`CT-02` passando.

| | |
| --- | --- |
| Design docs | [02 G3](../02-g3-persistencia.md), [03 G5](../03-g5-exclusividade.md) (esquema), [04 G4](../04-g4-regulamento.md) (índice e busca), [08 API](../08-r7-api.md) (verificação) |
| FDDs | [02 Reserva exclusiva](../fdd/02-reserva-exclusiva.md), [04 API HTTP](../fdd/04-api-http.md) |
| Camadas | Estático (C), Unidade (U), Integração (I), API (A), E2E (passo 1) |
| Dublês | Nenhum: SQLite real em `tmp_path` e regulamento real |
| Precisa de chave? | Não |
| Portão | Passo 1 do avaliador passa; a busca devolve o Art. 22 para a pergunta da piscina; o índice único recusa a segunda reserva ativa |
| Estratégia | [testes.md](testes.md) |

## Estratégia nesta onda

Tudo nesta onda é **determinístico e sem LLM**: banco, carga, busca do regulamento e rotas de leitura. Por isso é aqui que a base da pirâmide ganha volume.

- **Busca do regulamento: unidade pura.** O parser e o ranking são funções sobre texto. A bateria de perguntas (U-03) é o teste mais importante da G4, porque decide o que entra nos eventos. Ela é escrita **antes** da busca: as perguntas e o capítulo esperado de cada uma são a especificação.
- **Banco: integração com arquivo real.** Esquema, pragmas e restauração só se provam com SQLite em arquivo. Cada teste cria o próprio banco em `tmp_path` com a fixture `tmp_db`.
- **Rotas de verificação: API sem modelo.** O `TestClient` do FastAPI sobe o app sem `Runner`. É a primeira vez que a fixture `api_client(tmp_path)` aparece.
- **E2E começa aqui.** O esqueleto de `scripts/evaluator.py` restaura e sobe a API pelo Docker Compose (`--mode docker`, padrão) ou como subprocesso (`--mode local`) e confere o passo 1. O mesmo esqueleto recebe os passos 2 a 14 na Onda 4.
- **Container responde de verdade.** Com `aurora-api` funcionando, CT-02 prova que a imagem publica a porta certa, usa o volume e mantém o WAL.

Fora do caminho crítico: U-02 a U-04 podem ser feitos em paralelo à Onda 0, porque não dependem do ADK.

## Pré-condições

- Onda 0 com go. C-01 a C-03 e U-01 passando.
- `pytest` no grupo `dev` e fixtures `tmp_db` e `api_client(tmp_path)` em `tests/conftest.py`.

## Testes

### Unidade — regulamento

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| U-02 | Parser | 14 capítulos e 96 artigos; o Art. 22 está no Cap. IV; incisos e parágrafo único ficam dentro do artigo |
| U-03 | Bateria de perguntas | Cada pergunta cai no capítulo esperado. Mínimo: 3 redações por capítulo e "Até que horas a piscina funciona aos domingos?" → Cap. IV, Art. 22, com "20h" no texto |
| U-04 | Limites (G4-02, G4-03) | Para toda pergunta da bateria: no máximo 2 artigos, todos do mesmo capítulo. Pergunta sem relação ("qual a capital da França?") → nada encontrado, sem texto |

A bateria de U-03 inclui perguntas perto das frases-isca (coleira cor de mostarda, Art. 54; plástico bolha lilás, Art. 65), para garantir que perguntas de piscina não puxem esses capítulos.

### Integração — banco

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| I-01 | Restauração idempotente e migrations (G3-01 a G3-03) | `alembic_version` presente após inicialização; rodar migrations e restaurar duas vezes dá o mesmo conteúdo em `reservations` e `visitors`; inicializar com banco existente não muda nenhuma linha; restaurar não toca em `SESSIONS_DB` |
| I-03 | Índice único parcial (G5-01) | `INSERT` de segunda reserva `active` na mesma área e data → `IntegrityError`; com a primeira `cancelled`, o `INSERT` passa |
| I-11 | WAL | `PRAGMA journal_mode` devolve `wal` no `condominium.db` e, depois da configuração do serviço de sessão (T-G3-06), no `sessions.db` |
| C-08 | Índice e migration presentes | `ux_active_reservation` e `alembic_version` aparecem em `sqlite_master` depois da subida |

Complemento de G3-06 sem o repositório (que só chega na Onda 2): depois de restaurar, os códigos da carga estão em `issued_codes`, e uma segunda restauração não apaga códigos já emitidos.

### API — rotas de verificação

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| A-11 | `GET /apartamentos/{n}/reservas` e `/visitantes` | Formato exato do enunciado; só reservas `active`, ordenadas por data; uma linha inserida direto no banco aparece sem reiniciar (leitura direta, R7-06) |

### E2E — passo 1

| Passo | Verifica | Critério de passagem |
| --- | --- | --- |
| E-01 | Restaurar, subir, ler | `GET /apartamentos/101/reservas` lista `RSV-1377`; `GET /apartamentos/302/visitantes` lista Marina Duarte |

Ainda sem Gemini: o passo 1 não chama o modelo.

### Container

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| CT-02 | Subida pelo Compose | `docker compose up -d --wait` fica `healthy` (`/saude`); `curl localhost:8000/apartamentos/101/reservas` responde do host; `docker compose port api 8000` mostra só `127.0.0.1`; `PRAGMA journal_mode` = `wal` nos dois bancos dentro do container |

## Regressão

C-01 a C-03, C-11, U-01 e CT-01 (Onda 0).

## Como rodar

```bash
./scripts/ci/all.sh                                        # higiene, qualidade, segurança e todas as 4 camadas
./scripts/ci/tests.sh all                                  # static, unit, integration e api separados
uv run python scripts/evaluator.py --until 1                 # API no container
uv run python scripts/evaluator.py --until 1 --mode local    # API via uv run
./scripts/container-tests.sh CT-01 CT-02
```

## Evidência a registrar

- Saída do `pytest` com a contagem por marcador.
- Tabela da bateria de U-03: pergunta, capítulo esperado, capítulo obtido, artigos devolvidos.

## Fica para depois

- Gravação concorrente (I-04) e códigos depois de restaurar com reservas novas (I-02): precisam de `criar_reserva`, na Onda 2.
- A tool `consultar_regulamento` (I-12): Onda 2.
