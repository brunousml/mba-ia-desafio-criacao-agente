# Resultados do Spike da Confirmação (Onda 0)

| | |
| --- | --- |
| Data | 08/12/2026 |
| Versão do ADK testada | `google-adk[db]==2.2.0` (`sqlalchemy[asyncio]` + `greenlet` + `aiosqlite`) |
| `google-genai` | `2.34.0` |
| Modelos testados | `ModeloFalso` (`BaseLlm`), Ollama `qwen3.8:27b-mlx` (via `LiteLlm`), Gemini `gemini-3.1-flash-lite-preview` (Google AI Studio, `Gemini` do ADK com `retry_options`). |
| Decisão | **Go** em `google-adk[db]==2.2.0` + `sqlalchemy[asyncio]`, topologia mista **sem** bloqueios de transferência (`disallow_transfer_to_parent=False`, `disallow_transfer_to_peers=False`), `resumability_config=None` (desligada), `FunctionTool(..., require_confirmation=...)` (C4). Confirmada com Gemini em 09/12/2026: smoke test + S-1 a S-8 (portão da Onda 0) passaram em 3/3 rodadas. |

---

## 1. Matriz de combinações (`ModeloFalso` + `DatabaseSessionService` em SQLite WAL)

| Combinação | Bloqueios (`disallow_transfer_*`) | Retomada (`is_resumable`) | `invocation_id` na retomada | Modo confirmação | S-1 | S-2 | S-3 | S-4 | S-5 | S-6 | S-7 | S-8 | S-10 | S-11 | S-12 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **C1** | `True` | `True` | Sim | `require_confirmation` | **FAIL** | **FAIL** | **FAIL** | **FAIL** | PASS | PASS | PASS | **FAIL** | PASS* | PASS* | PASS* |
| **C2** | `False` | `True` | Sim | `require_confirmation` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| **C3** | `True` | `False` | Não | `require_confirmation` | **FAIL** | **FAIL** | **FAIL** | **FAIL** | PASS | PASS | PASS | **FAIL** | PASS* | PASS* | PASS* |
| **C4 (vencedora)** | `False` | `False` | Não | `require_confirmation` | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** |
| **C5** | `False` | `True` | Não | `require_confirmation` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| **C6** | `False` | `True` | Sim | `request_confirmation` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |

*\*Em C1 e C3, S-10/S-11/S-12 não executaram a tool porque a própria retomada falha silenciosamente com bloqueios ativos.*

### Por que C1 e C3 falharam silenciosamente (causa raiz no código do ADK 2.2.0)

Em `google/adk/runners.py` (linhas 999–1016):

- Para `LlmAgent` em modo `chat`, `Runner.run_async` chama `self._find_agent_to_run(session, self.agent)` **antes** de gravar `new_message` em `session.events`.
- Dentro de `_find_agent_to_run` (linhas 1722–1765), `find_matching_function_call(session.events)` ainda não vê o `FunctionResponse` da confirmação.
- O método cai no laço que procura o último agente transferível (`_is_transferable_across_agent_tree`). Quando `especialista` tem `disallow_transfer_to_parent=True`, ele é considerado não transferível e o `Runner` cai de volta para `principal`.
- `principal` não possui a tool `gravar` em `canonical_tools`, então `_RequestConfirmationLlmRequestProcessor` não executa nada e devolve lista vazia de eventos (`status=200`, `autores=[]`, `reservas_count=0`). **É exatamente a falha silenciosa alertada no enunciado.**

### Por que C4 venceu sobre C2/C5/C6

- **Sem `disallow_transfer_to_parent` / `disallow_transfer_to_peers` (`False`):** o `Runner` mantém `especialista` na retomada (S-1, S-2, S-3, S-8 passam), e o especialista consegue transferir de volta para `principal` em S-6.
- **`resumability_config=None` (`is_resumable=False`):** evita o `UserWarning: [EXPERIMENTAL] ResumabilityConfig`, não emite eventos extras `endOfAgent`, não exige passar `invocation_id` manualmente (`_run_node_async` resolve a partir do `FunctionResponse` via `_resolve_invocation_id_from_fr`), e passa todos os cenários inclusive após reinício completo do `DatabaseSessionService`/`Runner` (S-3).
- **`FunctionTool(func, require_confirmation=...)` (Opção A):** o corpo da tool só executa após aprovação, evita duplicação de lógica/estado dentro da tool, e em caso de recusa o ADK devolve exatamente `{'error': 'This tool call is rejected.'}` ao modelo.

---

## 2. Evidências dos cenários adicionais (S-10, S-11, S-12) e S-9 (Ollama)

| Cenário | Combinação | Resultado | Evidência |
| --- | --- | --- | --- |
| **S-9 (T-F-06 + S-1/S-2)** | C4 + Ollama `qwen3.8:27b-mlx` | **PASS** | Smoke test `somar(17, 25)` → `42` (24,88 s cold start). S-1 aprovou e gravou `id=1, area=salao, apartamento=101` (8,74 s pedido / 3,40 s aprovação). S-2 negou com `reservas_delta=0` e resposta normal (7,18 s / 5,72 s). Nota: `qwen3.8` retorna `Part(thought=True, text=...)` junto com a resposta; na API final filtrar `if p.text and not p.thought`. |
| **S-1/S-2/S-3 + T-F-06 (Gemini)** | C4 + Gemini `gemini-3.1-flash-lite-preview`, 3 rodadas (`spike/rodar_real.py --provider gemini --repeticoes 3`) | **PASS (3/3)** | Smoke `somar(17, 25)` → `42` (2,28 s). S-1 aprovou e gravou `salao`/`101`; S-2 negou com `reservas_delta=0`; S-3 aprovou **após reinício** de `DatabaseSessionService`/`App`/`Runner` e gravou `espaco gourmet`/`201`. Latência por chamada: 0,91 s a 2,59 s (média 1,73 s, 18 medições). Nota: na negação (S-2), em 2 de 3 rodadas o Gemini transferiu para `principal` e emitiu texto extra após a recusa; a reserva não é gravada (G1 preservada), mas o texto de resposta varia; os testes de API não devem assertar o texto. |
| **S-1 a S-8 (Gemini, matriz completa)** | C4 + Gemini `gemini-3.1-flash-lite-preview`, 3 rodadas (`spike/matriz.py --gemini --repeticoes 3`) | **PASS (24/24)** | S-4: reenvio → `409`, 1 reserva. S-5: mensagem nova após confirmação responde (autor `principal`). S-6: após a transferência o `principal` volta a responder. S-7: eventos do pai contêm `consulta` e **não** contêm `ler_regra` nem o texto-isca do capítulo; a resposta final traz o horário correto. S-8: duas sessões aprovando juntas → `200`/`200`, `reservas_delta=2`, sem `database is locked`. S-10 a S-12 só registram comportamento e ficam com `ModeloFalso`. Evidência: `var/spike/matriz_gemini.json`. |
| **S-10 (sem troca de agente)** | C4 + `ModeloFalso` | **PASS** | Mensagem nova sem transferência: `executou_sem_aprovacao=False`, pendência continua listada (`1`), aprovação posterior executa `1` vez (`status=200`). |
| **S-10 (com troca de agente)** | C2 / C4 / C5 + `ModeloFalso` | **Atenção** | Se a mensagem intermediária **transferir** de volta para `principal` enquanto a pendência do `especialista` está aberta, aprovar depois **não executa** (`ok_autores=[]`, `reservas=0`), porque o último agente ativo passa a ser `principal`. Nada executa sem aprovação (G1 preservada), e `verificar_retomada` (FDD 03) detecta e loga `ERROR confirmacao.retomada_sem_execucao`. |
| **S-11 (falha do modelo na retomada)** | C4 + `ModeloFalso` | **Confirmado** | `_RequestConfirmationLlmRequestProcessor` executa a tool **antes** de chamar o LLM. Na falha simulada do LLM, `tool_executou_antes_do_llm=1` e `fr_confirmacao_gravada_no_banco=True`. Ou seja, o pior caso ("pendência some sem executar") **não ocorre** quando o LLM falha na sumarização. |
| **S-12 (duas confirmações simultâneas na mesma sessão, sem trava nossa)** | C4 + `ModeloFalso` | **Confirmado** | Sem `asyncio.Lock` por sessão: uma requisição retorna `200` (`execucoes_tool=1`) e a outra dispara `ValueError: The session has been modified in storage since it was loaded.` (concorrência otimista do `DatabaseSessionService`), que viraria `500`. Com o `asyncio.Lock` por `session_id` (FDD 03), a segunda espera e recebe `409` limpo. |

---

## 3. Respostas das perguntas fora da matriz

| Pergunta | Resposta confirmada no ADK 2.2.0 | Evidência |
| --- | --- | --- |
| `DatabaseSessionService` repassa `connect_args` ao engine? URL e driver? | **Sim.** `DatabaseSessionService(db_url, **kwargs)` repassa `**kwargs` direto a `create_async_engine(db_url, **engine_kwargs)`. URL: `sqlite+aiosqlite:///<caminho>`. Requer `google-adk[db]==2.2.0` **+** `sqlalchemy[asyncio]` (para `greenlet`) **+** `aiosqlite`. | `database_session_service.py:208-221` + S-8 sem `database is locked`. |
| `tool_context` some da declaração enviada ao modelo? | **Sim.** `FunctionTool` detecta `ToolContext` e passa em `ignore_params`. | `parametersJsonSchema` de `gravar` contém apenas `area` e `data`. |
| State com `apartamento` persiste e é lido pela tool após reinício? | **Sim.** Em S-3, após `db_engine.dispose()` e recriação de `DatabaseSessionService`/`App`/`Runner`, `tool_context.state.get("apartamento")` retornou `"201"`. | S-3 (`reserva_criada.apartamento == "201"`). |
| Tool síncrona roda no event loop ou em thread? | **No event loop (`MainThread`).** `FunctionTool._invoke_callable` chama `target(**args_to_call)` diretamente sem `to_thread`. | `function_tool.py:295-298` + `thread_name == "MainThread"` em S-1/S-3. |
| Texto devolvido ao modelo quando a confirmação é negada | Com `require_confirmation`: `{'error': 'This tool call is rejected.'}`. Com `request_confirmation` manual: o retorno da própria tool (`{'status': 'negada'}`). | `function_tool.py:273` + eventos de S-2. |
| Aliases de `model_dump(mode="json", by_alias=True)` nos eventos | camelCase: `invocationId`, `longRunningToolIds`, `nodeInfo`, `content.parts[].functionCall`, `content.parts[].functionResponse`, `actions.stateDelta`, `actions.transferToAgent`, `actions.requestedToolConfirmations`. **Importante:** usar `mode="json"` porque `long_running_tool_ids` é um `set`. | Dump de S-1. |
| Nomes dos campos dentro de `adk_request_confirmation.args` | camelCase: `originalFunctionCall` (`id`, `name`, `args`) e `toolConfirmation` (`hint`, `confirmed`, `payload` opcional). | `functions.py:368-373` + dump de S-1. |
| Opções de retry e classes de erro do `google-genai` | `Gemini(model=..., retry_options=types.HttpRetryOptions(attempts=4, initial_delay=1.0, max_delay=30.0))` (campos: `attempts`, `initial_delay`, `max_delay`, `exp_base`, `jitter`, `http_status_codes`). Classes de erro em `google.genai.errors`: `APIError` (base), `ClientError` (4xx, inclui `429`), `ServerError` (5xx). | `google_llm.py:140-155` + inspeção de `google.genai.errors`. |
| O ADK emite spans OTel por modelo e tool? | **Sim.** Emite `invocation`, `call_llm`, `generate_content <model>` e `execute_tool (merged)` via `opentelemetry-api`/`opentelemetry-sdk`. | `runners.py`, `base_llm_flow.py`, `functions.py`, `telemetry/tracing.py`. |
| O ADK aceita um `BaseLlm` próprio? | **Sim.** Basta subclassear `BaseLlm`, implementar `generate_content_async` e `supported_models`. | `spike/modelo_falso.py` rodou toda a matriz. |
| Latência por mensagem | Ollama `qwen3.8:27b-mlx`: 3,4 s a 8,7 s (quente). **Gemini `gemini-3.1-flash-lite-preview`:** 0,91 s a 2,59 s, média 1,73 s. | `var/spike/real_ollama.json`, `var/spike/real_gemini.json`. |

---

## 4. Fechamento do Go (B5 — Gemini)

Concluído em 09/12/2026 com:

```bash
PYTHONPATH=. uv run python spike/rodar_real.py --provider gemini --repeticoes 3
```

Smoke test (T-F-06) e S-1, S-2 e S-3 passaram nas 3 rodadas. Depois, `PYTHONPATH=. uv run python spike/matriz.py --gemini --repeticoes 3` cobriu S-1 a S-8 (24/24). O ID `gemini-3.1-flash-lite-preview` existe na conta e é o padrão de `config.py`. Observação operacional: `.env` copiado de `.env.example` deixa variáveis vazias; `carregar_config` trata vazio como ausente (corrigido em `config.py`).

---

## 5. Evidências brutas (amostras JSON)

### Declaração da tool `gravar` (`tool_context` omitido)

```json
{
  "description": "Grava uma reserva de teste para o apartamento da sessao.",
  "name": "gravar",
  "parametersJsonSchema": {
    "properties": {
      "area": { "title": "Area", "type": "string" },
      "data": { "title": "Data", "type": "string" }
    },
    "required": ["area", "data"],
    "title": "gravarParams",
    "type": "object"
  }
}
```

### Evento `adk_request_confirmation` (`model_dump(mode="json", by_alias=True, exclude_none=True)`)

```json
{
  "content": {
    "parts": [
      {
        "functionCall": {
          "id": "adk-32656eb7-10ae-4cff-af0b-f489383676a4",
          "args": {
            "originalFunctionCall": {
              "id": "adk-03a2ae89-eb07-4672-87d2-e7969e814eaf",
              "args": { "area": "salao", "data": "2026-12-20" },
              "name": "gravar"
            },
            "toolConfirmation": {
              "hint": "Please approve or reject the tool call gravar() by responding with a FunctionResponse with an expected ToolConfirmation payload.",
              "confirmed": false
            }
          },
          "name": "adk_request_confirmation"
        }
      }
    ],
    "role": "user"
  },
  "invocationId": "e-5707e23d-f2c4-4ee3-ab7d-63394724521b",
  "author": "especialista",
  "actions": {
    "stateDelta": {},
    "artifactDelta": {},
    "requestedAuthConfigs": {},
    "requestedToolConfirmations": {}
  },
  "nodeInfo": { "path": "principal@1/especialista@1" },
  "longRunningToolIds": ["adk-32656eb7-10ae-4cff-af0b-f489383676a4"],
  "id": "80381ad8-e9e5-4951-9341-43b5f65415a8",
  "timestamp": 1796765484.654587
}
```

### Resultado S-9 com Ollama (`qwen3.8:27b-mlx`)

- **Smoke test (T-F-06):** `passou=true`, `chamadas_tool=[[17, 25]]`, `latencia_s=24.88` (cold start).
- **S-1 (aprovar):** `passou=true`, pendência `adk-415dc8ab-c051-423b-b833-da7ac410ecd2`, gravação `{"id": 1, "area": "salao", "data": "2026-12-20", "apartamento": "101", "thread_name": "MainThread"}`.
- **S-2 (negar):** `passou=true`, `reservas_delta=0`, agente comunicou a recusa normalmente.
- **Latências (quente):** `[8.74, 3.4, 7.18, 5.72]` segundos.
