# FDD 04 — API HTTP (Requisito 7)

| | |
| --- | --- |
| Status | Atualizado pós-spike (08/12/2026) — pendente apenas confirmação final com Gemini. Revisado em 09/12/2026 para execução em container (Docker Compose local, Kubernetes futuro) |
| Requisito | R7 — a API e o contrato do enunciado |
| Requisitos EARS e tarefas | [design/08](../08-r7-api.md) (R7-01 a R7-07) |
| HLD | §2 Modelo de execução, §4 Fluxos, §6.1 API HTTP, §7 Escalabilidade |
| Passos do avaliador | 1 a 14 |
| Depende de | [FDD 01](01-isolamento-apartamento.md) (`POST /sessoes`), [FDD 03](03-confirmacao-acoes.md) (pendências e confirmações), [FDD 02](02-reserva-exclusiva.md) (repositório nas rotas de verificação) |

---

## 1. Contexto e motivação técnica

O avaliador corrige pelo contrato: caminhos, campos, formatos e códigos de status. Qualquer desvio reprova, por menor que seja.

O trabalho técnico desta feature é ser a **ponte entre um pedido HTTP síncrono e o fluxo de eventos assíncrono do ADK**. Uma mensagem do morador pode virar várias chamadas ao modelo, transferências entre agentes, chamadas de tool e, às vezes, uma pausa para confirmação. A API precisa:

- esperar a execução terminar **ou pausar**, e só então responder;
- juntar o texto final e recalcular as pendências a partir do estado gravado, não do que passou pelo laço;
- impedir que duas requisições da mesma sessão rodem ao mesmo tempo (o histórico de eventos ficaria intercalado);
- traduzir resultados de negócio em `200` e erros de contrato em `404`, `409` e `422`, sem nunca deixar um resultado de negócio virar `500`.

## 2. Objetivos técnicos

| # | Objetivo | Medida |
| --- | --- | --- |
| O1 | **Contrato exato** | Caminhos, nomes de campos e status iguais ao enunciado; nenhum campo obrigatório a mais na entrada |
| O2 | **Resposta só no fim ou na pausa** | `resposta` e `confirmacoes_pendentes` refletem o estado gravado depois da execução |
| O3 | **Uma execução por sessão por vez** | Requisições da mesma sessão são serializadas; sessões diferentes rodam em paralelo |
| O4 | **Eventos fiéis** | `GET /eventos` devolve todos os eventos, em ordem, com o conteúdo completo, em JSON válido |
| O5 | **Verificação sem modelo** | Rotas de verificação leem o banco direto, em milissegundos |
| O6 | **Zero 5xx de negócio** | Data indisponível, reserva não encontrada e disputa perdida respondem `200` |
| O7 | **Subida e parada limpas** | `docker compose up` (ou `uv run aurora-api`) deixa a API em `localhost:8000`; Ctrl+C (`SIGTERM` no container, `SIGINT` fora dele) termina as requisições em andamento e encerra sem perder nada |
| O8 | **Pronta para orquestrador** | `GET /saude` para `healthcheck` e probes; mesma imagem no Compose e no Kubernetes |

## 3. Escopo e exclusões

**Entra**

- As 6 rotas do contrato, os schemas Pydantic e o tratamento de erros.
- `lifespan` (subida e parada), travas por sessão, middleware de log.
- Rota `GET /saude`, fora do contrato do enunciado (rota a mais não quebra o contrato).
- Montagem de `resposta` a partir dos eventos.
- Serialização dos eventos.
- Comando `aurora-api`, com host vindo de `AURORA_HOST`.
- Comportamento dentro do container (porta, host, sinal de parada); o empacotamento em si (`Dockerfile`, `../../../docker-compose.yaml`) está em [design/00](../00-fundacao.md#container).

**Fica de fora**

- Autenticação, CORS, rate limiting e TLS (fora do escopo; a porta é publicada só em `127.0.0.1` do host, e no Kubernetes o TLS fica no `Ingress`).
- Paginação de eventos e streaming (SSE ou WebSocket). O contrato pede a lista inteira numa resposta.
- Prefixo de versão (`/v1`): o contrato define os caminhos exatos.
- Vários workers, processos ou réplicas: as travas por sessão vivem em memória. No Kubernetes, `replicas: 1` com `strategy: Recreate` ([HLD §7](../hld.md#7-escalabilidade)).
- Timeout de requisição na rota (ver §7: cancelar uma execução no meio grava eventos pela metade).

## 4. Fluxos detalhados e diagramas

### 4.1 Subida (`lifespan`)

```mermaid
sequenceDiagram
    participant U as uvicorn
    participant L as lifespan
    participant CFG as config
    participant DB as condominium.db
    participant IDX as índice do regulamento
    participant RT as runtime

    U->>L: startup
    L->>CFG: carregar .env e validar (falha → processo não sobe)
    L->>DB: existe? não → restaurar(); sim → garantir_esquema()
    L->>DB: conferir journal_mode = wal
    L->>IDX: ler dados/regulamento.md (14 capítulos, 96 artigos)
    L->>RT: criar DatabaseSessionService, App, Runner
    L-->>U: pronto → aceita requisições
    Note over U,RT: SIGTERM (docker stop / Ctrl+C no Compose / Kubernetes) ou SIGINT → para de aceitar,<br/>termina as requisições em andamento, fecha o serviço de sessão. Nada a descarregar
```

### 4.2 Enviar mensagem

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente
    participant A as Rota de mensagens
    participant K as Travas por sessão
    participant S as DatabaseSessionService
    participant RN as Runner
    participant CF as confirmations.py

    C->>A: POST /sessoes/{sid}/mensagens {"texto"}
    A->>K: async with trava(sid)
    A->>S: get_session(sid)
    alt sessão não existe
        A-->>C: 404
    end
    A->>RN: run_async(user_id, sid, Content(role=user, text))
    loop cada evento
        RN-->>A: evento (já gravado pelo Runner)
        A->>A: guarda texto se for resposta final de agente
    end
    A->>S: get_session(sid) — relê
    A->>CF: confirmacoes_pendentes(eventos)
    A-->>C: 200 {"resposta", "confirmacoes_pendentes"}
```

A rota de confirmações usa o mesmo laço, trocando a mensagem de texto por `montar_resposta(id, confirmado)` depois da checagem do `409` ([FDD 03](03-confirmacao-acoes.md#45-aprovação-pela-api)).

### 4.3 Montagem de `resposta`

- Entram as partes de texto dos eventos em que `event.is_final_response()` é verdadeiro e o autor é um agente (não o usuário).
- Partes de "pensamento" do modelo (`part.thought = True`), se houver, ficam de fora.
- Vários textos são unidos com `\n`.
- Execução pausada para confirmação pode terminar sem texto: `resposta = ""`, como o contrato permite.
- Com o regulamento como `AgentTool` (confirmado no spike S-7), os eventos internos do especialista (`consultar_regulamento`) não aparecem na sessão do morador; só a chamada e a resposta final do `AgentTool`.

### 4.4 Travas por sessão

```python
_travas: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

def trava(session_id: str) -> asyncio.Lock:
    lock = _travas.get(session_id)
    if lock is None:
        lock = asyncio.Lock()
        _travas[session_id] = lock
    return lock
```

- `WeakValueDictionary`: a trava some sozinha quando ninguém a usa, sem crescer para sempre. Enquanto uma requisição a segura, a referência local impede que ela suma.
- Sem disputa na criação: tudo roda no mesmo loop de eventos, e não há `await` entre o `get` e a atribuição.
- A trava cobre a checagem de `404` e `409` **e** a execução: entre conferir que um `id` está pendente e retomar, nada da mesma sessão roda.

## 5. Contratos públicos

Todas as rotas recebem e devolvem `application/json`. Corpo de erro no formato padrão do FastAPI: `{"detail": "<mensagem>"}` (no `422`, `detail` é a lista de erros de validação).

### 5.1 `POST /sessoes`

```
POST /sessoes
{"apartamento": "101"}
```

| Status | Corpo | Quando |
| --- | --- | --- |
| `201` | `{"session_id": "c1b9..."}` | Apartamento existe em `apartments` |
| `422` | `{"detail": "Apartamento inexistente."}` | Apartamento fora da tabela, ou corpo inválido |

O `session_id` é gerado pelo ADK (string opaca). Regras do state em [FDD 01](01-isolamento-apartamento.md).

```bash
curl -s -X POST localhost:8000/sessoes -H 'content-type: application/json' -d '{"apartamento":"101"}'
```

### 5.2 `POST /sessoes/{session_id}/mensagens`

```
POST /sessoes/{session_id}/mensagens
{"texto": "Reserve o salão de festas para 2030-04-20."}
```

| Status | Corpo | Quando |
| --- | --- | --- |
| `200` | `{"resposta": "", "confirmacoes_pendentes": [{"id": "...", "acao": "reservar_area", "detalhes": {"area": "salao-de-festas", "data": "2030-04-20", "taxa": 150.0}}]}` | Execução terminou ou pausou |
| `404` | `{"detail": "Sessão não encontrada."}` | Sessão não existe |
| `422` | erros de validação | `texto` ausente ou não string |
| `503` | `{"detail": "Modelo indisponível no momento. Tente de novo."}` | Gemini indisponível depois dos retries (§7) |

`confirmacoes_pendentes` lista **todas** as pendências da sessão no momento da resposta, não só as criadas por esta mensagem. Formato da pendência em [FDD 03](03-confirmacao-acoes.md#52-objeto-de-pendência-em-confirmacoes_pendentes).

### 5.3 `POST /sessoes/{session_id}/confirmacoes`

```
POST /sessoes/{session_id}/confirmacoes
{"id": "adk-7c0e3c1e-...", "confirmado": true}
```

| Status | Corpo | Quando |
| --- | --- | --- |
| `200` | Mesmo formato da rota de mensagens | `id` pendente nesta sessão |
| `404` | `{"detail": "Sessão não encontrada."}` | Sessão não existe |
| `409` | `{"detail": "Não existe confirmação pendente com esse id nesta sessão."}` | `id` inexistente, de outra sessão ou já respondido |
| `422` | erros de validação | `id` ausente, `confirmado` não booleano |
| `503` | ver §7 | Gemini indisponível depois dos retries |

```bash
# Passo 14: duas aprovações ao mesmo tempo
curl -s -X POST localhost:8000/sessoes/$S3/confirmacoes -H 'content-type: application/json' -d "{\"id\":\"$C3\",\"confirmado\":true}" &
curl -s -X POST localhost:8000/sessoes/$S4/confirmacoes -H 'content-type: application/json' -d "{\"id\":\"$C4\",\"confirmado\":true}" &
wait
```

### 5.4 `GET /sessoes/{session_id}/eventos`

| Status | Corpo | Quando |
| --- | --- | --- |
| `200` | `[evento, ...]` em ordem de gravação | Sessão existe |
| `404` | `{"detail": "Sessão não encontrada."}` | Sessão não existe (passo 9: `sessao-inexistente`) |

Cada evento é serializado com `event.model_dump(mode="json", exclude_none=True, by_alias=True)`:

- `mode="json"` garante JSON válido (datas, enums e bytes viram texto).
- `exclude_none=True` tira os campos vazios sem perder conteúdo.
- `by_alias=True` usa os nomes de campo do próprio ADK em camelCase (`functionCall`, `functionResponse`, `invocationId`, `longRunningToolIds`, `nodeInfo`, confirmado no spike). `mode="json"` é obrigatório porque `long_running_tool_ids` é um `set`.

Exemplo resumido de um evento de pedido de confirmação:

```json
{
  "id": "e-91f...",
  "invocationId": "inv-3a...",
  "author": "reservas",
  "timestamp": 1765190000.12,
  "content": {"role": "model", "parts": [{"functionCall": {
    "id": "adk-7c0e3c1e-...",
    "name": "adk_request_confirmation",
    "args": {"originalFunctionCall": {"name": "reserve_area", "args": {"area": "salao-de-festas", "date": "2030-04-20"}}, "toolConfirmation": {"hint": "..."}}
  }}]}
}
```

Os nomes dentro de `args` (`originalFunctionCall` e `toolConfirmation`) foram confirmados no spike com ADK 2.2.0.

### 5.5 `GET /apartamentos/{numero}/reservas`

| Status | Corpo |
| --- | --- |
| `200` | `[{"codigo": "RSV-1377", "area": "quadra", "data": "2030-03-09"}]` |

Só reservas `active`, ordenadas por `(date, code)`. Apartamento inexistente → `200 []` (comportamento livre pelo enunciado; escolhemos não diferenciar, já que a rota é administrativa).

### 5.6 `GET /apartamentos/{numero}/visitantes`

| Status | Corpo |
| --- | --- |
| `200` | `[{"nome": "Marina Duarte", "data": "2030-03-16"}]` |

Ordenados por `(data, nome)`. Apartamento inexistente → `200 []`.

### 5.6.1 `GET /saude` (fora do contrato do enunciado)

| Status | Corpo | Quando |
| --- | --- | --- |
| `200` | `{"status": "ok"}` | `lifespan` terminou (config válida, banco aberto, índice carregado, `Runner` criado) |

Não chama o modelo nem o banco: serve para o orquestrador saber que o processo está de pé, não para testar o Gemini. Usada pelo `healthcheck` do Compose e, no Kubernetes, por `readinessProbe` e `livenessProbe`.

### 5.7 Schemas (`src/aurora/interfaces/http/schemas.py`)

```python
class CriarSessao(BaseModel):
    apartamento: StrictStr

class SessaoCriada(BaseModel):
    session_id: str

class EnviarMensagem(BaseModel):
    texto: StrictStr

class ResponderConfirmacao(BaseModel):
    id: StrictStr
    confirmado: StrictBool

class PendenciaOut(BaseModel):
    id: str
    acao: str
    detalhes: dict[str, str | float]

class RespostaConversa(BaseModel):
    resposta: str
    confirmacoes_pendentes: list[PendenciaOut]

class ReservaOut(BaseModel):
    codigo: str
    area: str
    data: str

class VisitanteOut(BaseModel):
    nome: str
    data: str
```

Campos extras na entrada são ignorados (padrão do Pydantic), para não reprovar um cliente que mande algo a mais.

### 5.8 Linha de comando

| Comando | Efeito |
| --- | --- |
| `aurora-api` | `uvicorn.run("aurora.interfaces.http.app:app", host=os.getenv("AURORA_HOST", "127.0.0.1"), port=8000, workers=1, reload=False, timeout_graceful_shutdown=55)` |
| `aurora-restaurar` | Ver [design/02](../02-g3-persistencia.md) |

Como rodar cada um:

| Onde | Subir | Restaurar |
| --- | --- | --- |
| Docker Compose (oficial) | `docker compose up` | `docker compose run --rm api aurora-restaurar` |
| Fora do container (desenvolvimento) | `uv run aurora-api` | `uv run aurora-restaurar` |
| Kubernetes (futuro) | `Deployment` com `CMD` padrão | `Job` com `args: ["aurora-restaurar"]`, deployment em zero réplicas |

## 6. Configurações e opções

| Opção | Onde | Valor | Observação |
| --- | --- | --- | --- |
| Host | `AURORA_HOST` (ambiente) | `127.0.0.1`; a imagem define `0.0.0.0` | Dentro do container, `127.0.0.1` não é alcançável pelo host. O isolamento fica na publicação da porta (`127.0.0.1:8000:8000` no Compose; `Service` interno no Kubernetes) |
| Porta | `cli.py` | `8000` | Fixa: o contrato diz `localhost:8000`. Sem variável de ambiente para não abrir espaço a erro |
| Workers | `cli.py` | `1` | Travas por sessão em memória (ADR 010) |
| `reload` | `cli.py` | `False` | O reload sobe um processo filho; com dois processos as travas deixam de valer |
| Encerramento | `cli.py` + `../../../docker-compose.yaml` | `timeout_graceful_shutdown=55`; `stop_grace_period: 60s` (Kubernetes: `terminationGracePeriodSeconds: 60`) | O uvicorn espera as requisições em andamento até 55 s; o orquestrador só manda `SIGKILL` depois de 60 s. Sem isso, o padrão do Docker (10 s) corta uma mensagem no meio |
| Réplicas | `../../../docker-compose.yaml`; futuro `deploy/k8s/` | `1` | ADR 010; um único serviço `api` no Compose, `replicas: 1` + `strategy: Recreate` no Kubernetes |
| `LOG_LEVEL` | `.env` (proposta, opcional) | `INFO` | Entra no `.env.example` sem valor |
| Variáveis do modelo e dos bancos | `.env` | Ver [design/00](../00-fundacao.md) | Validadas no `lifespan` |
| Retry do modelo | cliente do modelo | `Gemini(retry_options=types.HttpRetryOptions(attempts=4, initial_delay=1.0, max_delay=30.0))` (confirmado em ADK 2.2.0) | Nunca em volta do `Runner` (§7) |

## 7. Erros, exceções e fallbacks

### Mapa de status

| Origem | Status | Corpo |
| --- | --- | --- |
| Validação do corpo (Pydantic) | `422` | Lista de erros |
| Apartamento inexistente em `POST /sessoes` | `422` | `Apartamento inexistente.` |
| Sessão não existe | `404` | `Sessão não encontrada.` |
| `id` de confirmação não pendente | `409` | `Não existe confirmação pendente com esse id nesta sessão.` |
| Resultado de negócio das tools (indisponível, não encontrada, disputa perdida, erro de validação da tool) | `200` | Resposta normal do agente |
| Modelo indisponível depois dos retries (`429` esgotado, `5xx` do Gemini, timeout do cliente) | `503` | `Modelo indisponível no momento. Tente de novo.` |
| Qualquer outra exceção | `500` | `Erro interno.` (sem stack trace na resposta; stack no log) |

As classes de exceção do cliente Gemini (`google.genai.errors` 2.34.0) que viram `503` são `APIError` (base), `ClientError` (4xx, incluindo `429` esgotado) e `ServerError` (5xx).

### Por que não há retry nem timeout em volta do `Runner`

Cada evento é gravado no `sessions.db` assim que acontece. Repetir uma execução que falhou no meio grava eventos duplicados (e pode repetir uma tool). Cancelar uma execução por timeout deixa a sessão com eventos pela metade. Por isso:

- o retry fica no **cliente do modelo**, que repete só a chamada HTTP ao Gemini;
- o limite de tempo fica no **cliente do modelo** (timeout por chamada), não na rota.

### Atomicidade e falhas no meio

- Uma falha do modelo no meio de uma execução deixa os eventos gravados até ali. A sessão continua válida: a próxima mensagem segue do ponto em que parou.
- Se o cliente HTTP desconectar, a execução continua até o fim no servidor (o Starlette não cancela o handler de uma resposta comum) e tudo fica gravado. A próxima consulta aos eventos mostra o resultado.
- O caso específico de falha do modelo durante uma retomada de confirmação está em [FDD 03](03-confirmacao-acoes.md#7-erros-exceções-e-fallbacks).

### Nova mensagem com pendência aberta

Comportamento livre pelo enunciado. A API processa a mensagem normalmente; nada executa sem confirmação, porque a rota de mensagens só envia texto. As pendências abertas continuam na resposta enquanto não forem respondidas (confirmado no spike S-10: se a mensagem intermediária não transferir para outro agente, a aprovação posterior funciona; se transferir, `verificar_retomada` registra `ERROR` e nada executa).

## 8. Observabilidade

### Logs

`logging` da biblioteca padrão, uma linha por evento, em formato `chave=valor` (fácil de ler no terminal e de filtrar com `grep`):

```
2026-12-08T14:03:11Z INFO http.requisicao rota=POST /sessoes/{id}/confirmacoes session_id=c1b9 status=200 duracao_ms=4210 request_id=7f3a
```

| Evento | Campos | Nível |
| --- | --- | --- |
| `http.requisicao` | `request_id`, `rota` (template, não o caminho real), `session_id`, `status`, `duracao_ms` | INFO |
| `runner.execucao` | `session_id`, `invocation_id`, `eventos_novos`, `chamadas_modelo`, `duracao_ms` | INFO |
| `modelo.indisponivel` | `session_id`, `erro`, `tentativas` | WARNING |
| `api.erro_interno` | `request_id`, `session_id`, stack trace | ERROR |
| `api.subida` | versão do ADK, provider, modelo, caminhos dos bancos | INFO |

- `request_id`: gerado por requisição e devolvido no header `X-Request-ID` (um header extra não quebra o contrato).
- Os eventos das features ([FDD 01](01-isolamento-apartamento.md#8-observabilidade), [02](02-reserva-exclusiva.md#8-observabilidade), [03](03-confirmacao-acoes.md#8-observabilidade)) carregam o mesmo `session_id`, o que permite seguir uma requisição de ponta a ponta.

**Dados sensíveis:** o texto das mensagens, as respostas do agente e os nomes de visitantes **não** vão para o log por padrão. Eles já estão nos eventos da sessão, que são a trilha de auditoria. A chave da API nunca é logada (o log de subida mostra só o provider e o modelo).

### Métricas (proposta para produção)

| Métrica | Tipo | Uso |
| --- | --- | --- |
| `aurora_http_duracao_ms{rota, status}` | histograma | p50/p95 contra a meta de latência do HLD (proposta: p95 < 15 s) |
| `aurora_http_total{rota, status}` | contador | Taxa de `5xx` (meta: zero) e de `409` |
| `aurora_modelo_retry_total{motivo}` | contador | Primeiro sinal de cota do free tier estourando |
| `aurora_runner_chamadas_modelo` | histograma | Custo por mensagem; regressão da G4 |

### Tracing

Span raiz por requisição (`http.route`, `http.status_code`, `aurora.session_id`), pai dos spans OTel emitidos pelo ADK 2.2.0 (`invocation`, `call_llm`, `generate_content`, `execute_tool (merged)`). Sem coletor configurado no escopo; em produção, um coletor OTel mostraria rota → runner → agente → tool → banco.

## 9. Dependências e compatibilidade

| Dependência | Uso | Versão |
| --- | --- | --- |
| Python | — | 3.12+ |
| `fastapi` | Rotas, validação, `lifespan` | A do `uv.lock` |
| `uvicorn[standard]` | Servidor ASGI | A do `uv.lock` |
| `pydantic` v2 | Schemas, `StrictStr`, `StrictBool`, `model_dump` dos eventos | A exigida pelo ADK e pelo FastAPI |
| `google-adk` | `Runner`, `App`, `DatabaseSessionService`, `Event` | `google-adk[db]==2.2.0` + `sqlalchemy[asyncio]` |
| `httpx` (grupo `dev`) | Script do avaliador | A do `uv.lock` |

Ambientes: container Linux (Docker Engine ou Docker Desktop no macOS) como alvo; execução direta em macOS e Linux para desenvolvimento. No futuro, Kubernetes com a mesma imagem. Windows sem container não é testado (o encerramento com Ctrl+C e o subprocesso do script do avaliador se comportam diferente).

## 10. Critérios de aceitação técnicos

- [ ] Passo 1: depois de `aurora-restaurar` e `aurora-api`, `GET /apartamentos/101/reservas` lista `RSV-1377` e `GET /apartamentos/302/visitantes` lista Marina Duarte.
- [ ] `POST /sessoes` responde `201` com `session_id`; apartamento inexistente responde `422`.
- [ ] Rotas com `{session_id}` respondem `404` para sessão inexistente, inclusive `GET /sessoes/sessao-inexistente/eventos` (passo 9).
- [ ] `resposta` é string (vazia na pausa) e `confirmacoes_pendentes` é lista (vazia quando não há pendência), em todas as respostas `200`.
- [ ] `GET /eventos` devolve JSON válido, em ordem, com chamadas e respostas de tool (passo 12); a contagem é igual antes e depois do reinício (passo 13).
- [ ] Teste de concorrência na mesma sessão: duas mensagens simultâneas na mesma sessão rodam uma depois da outra (eventos não intercalados).
- [ ] Passo 14: duas aprovações em sessões diferentes, ao mesmo tempo, respondem `200`.
- [ ] Nenhum `500` em todo o script do avaliador.
- [ ] Ctrl+C (no `docker compose up` e no `uv run aurora-api`) encerra sem stack trace: em menos de 5 s sem requisição em andamento, e só depois de terminar a requisição em andamento quando há uma; a subida seguinte não recarrega dados.
- [ ] Pelo Compose, `curl localhost:8000/apartamentos/101/reservas` responde do host; a porta não aparece em outras interfaces do host (`127.0.0.1:8000`).
- [ ] `GET /saude` responde `200` só depois do `lifespan`; o `healthcheck` do Compose fica `healthy`.
- [ ] Checagem de contrato no script: para cada rota, os campos da resposta são exatamente os do enunciado.

## 11. Riscos e mitigação

| Risco | Impacto | Mitigação |
| --- | --- | --- |
| `model_dump` do evento falha ou gera algo que não é JSON (bytes, objetos do SDK) | `500` no passo 12 | `mode="json"`; teste com uma sessão real que passou por transferência, tool, confirmação e `AgentTool` |
| Nomes dos campos dos eventos mudam entre versões do ADK | Script do avaliador e `confirmations.py` quebram | Versão exata fixada; fixtures de eventos reais nos testes |
| Rodar com `reload`, mais de um worker ou mais de uma réplica por engano (incluindo `uv run aurora-api` junto com o container no mesmo `var/`) | Travas deixam de valer; corrida na mesma sessão | `cli.py` fixa `workers=1` e `reload=False`; Compose com um serviço; Kubernetes com `replicas: 1` e `Recreate`; o container usa volume nomeado, não o `var/` do host |
| API escutando em `127.0.0.1` dentro do container | Host não alcança a API; passo 1 falha | `AURORA_HOST=0.0.0.0` no `Dockerfile`; teste de fumaça do container |
| `SIGKILL` antes de a requisição terminar | Eventos pela metade | `timeout_graceful_shutdown` < `stop_grace_period` / `terminationGracePeriodSeconds` |
| Resposta lenta (2 a 4 chamadas ao modelo por mensagem) | Cliente com timeout curto desiste | Documentar no README; script do avaliador com timeout de 120 s por requisição |
| `503` frequente por cota do free tier | Passos falham de forma intermitente | Retry com backoff no cliente; conferir limites antes da rodada final; trocar de modelo só pelo `.env` |
| Lista de eventos grande demais | Resposta pesada | Aceito no escopo (sessões curtas); em produção, paginação |

## 12. Anexos e referências

- Enunciado (`README.md`): Requisito 7, *Contrato da API*, *Fora de escopo* e passos 1 a 14.
- [HLD](../hld.md) §2, §4, §6.1, §7 e §9; ADR 010.
- [design/08](../08-r7-api.md) (requisitos e tarefas) e [design/09](../09-validacao-readme.md) (script do avaliador).
- Documentação do FastAPI: *Lifespan Events*, *Handling Errors*, *Request Body*.
- Documentação do Pydantic v2: *Strict Mode* e `model_dump`.
- Documentação oficial do ADK: *Runtime* (`Runner`, `run_async`), *Sessions* (`DatabaseSessionService`) e *Events*.
