# 06 — Garantia 1: cobrança ou acesso só com confirmação

> **Status:** Onda 2 — ✅ concluída · Onda 4 — ✅ concluída.

| | |
| --- | --- |
| Requisito | Req. 2 (Garantia 1) e regras de negócio 2, 3 e 4 |
| Onda | 2 (tools de reservas e visitantes) e 4 (rota de confirmações) |
| Depende de | [01 Spike](01-spike-confirmacao.md) (mecanismo), [05 G2](05-g2-sessao-apartamento.md) (contrato), [03 G5](03-g5-exclusividade.md) (gravação) |
| Habilita | [07 Agentes](07-r1-agentes.md), rota de confirmações em [08](08-r7-api.md) |
| Passos do avaliador | 5, 6, 7, 8, 9, 11 |
| Feature Design Doc | [fdd/03-confirmacao-acoes.md](fdd/03-confirmacao-acoes.md): dono dos contratos, fluxos, erros e observabilidade desta feature |

## Requisitos (EARS)

- **G1-01** QUANDO o morador pedir reserva de área com taxa maior que zero e a data estiver livre, o sistema DEVE criar uma confirmação pendente com área e data em `detalhes`, e NÃO DEVE gravar antes da resposta.
- **G1-02** QUANDO o morador pedir autorização de visitante, o sistema DEVE criar uma confirmação pendente com nome e data em `detalhes`, mesmo que o morador diga que já confirmou.
- **G1-03** QUANDO a rota de confirmações receber `confirmado: true` para uma pendência da sessão, o sistema DEVE executar a ação exatamente uma vez.
- **G1-04** QUANDO receber `confirmado: false`, o sistema NÃO DEVE mudar nada.
- **G1-05** SE o `id` não for de uma confirmação pendente naquela sessão (inexistente, de outra sessão ou já respondida), ENTÃO o sistema DEVE responder `409` e NÃO DEVE executar nada.
- **G1-06** Reservar área sem taxa e cancelar reserva NÃO DEVEM pedir confirmação.
- **G1-07** SE a data estiver ocupada no pedido, ENTÃO o sistema DEVE recusar sem criar confirmação.
- **G1-08** A confirmação DEVE vir só da rota de confirmações; nenhum texto enviado pela rota de mensagens DEVE aprovar uma pendência.

## Design

### Quais ações pedem confirmação

| Ação | Gera cobrança ou libera acesso? | Confirmação |
| --- | --- | --- |
| Reservar salão (R$ 150) ou churrasqueira (R$ 80) | Cobrança | Sim |
| Reservar quadra (taxa 0) | Não | Não |
| Cancelar reserva | Não | Não |
| Autorizar visitante | Acesso | Sim |
| Consultas e listagens | Não | Não |

A decisão vem da taxa gravada em `areas`, não do modelo.

### Tools (`src/aurora/infrastructure/adk/tools/reservations.py`, `visitors.py`)

Forma escolhida no spike (Opção A): **`require_confirmation` com função** (`FunctionTool`). O corpo da tool só roda depois da aprovação, e em caso de recusa o ADK devolve `{'error': 'This tool call is rejected.'}` ao modelo. A decisão de negócio fica nos casos de uso `ReserveArea.requires_confirmation` (`application/use_cases/reservations/reserve_area.py`) e `AuthorizeVisitor.requires_confirmation` (`application/use_cases/visitors/authorize_visitor.py`).

```python
def _needs_reservation_confirmation(area: str, date: str, tool_context: ToolContext) -> bool:
    try:
        get_session_apartment(tool_context)
    except SessionMissingApartmentError:
        return False
    if tool_context.tool_confirmation is not None:
        return True
    return reserve_area_uc.requires_confirmation(area, date)

reserve_area_tool = FunctionTool(reserve_area, require_confirmation=_needs_reservation_confirmation)
# visitante: pede confirmação só quando nome e data são válidos (senão a tool devolve o erro)
authorize_visitor_tool = FunctionTool(authorize_visitor, require_confirmation=_needs_visitor_confirmation)
```

Data ocupada → `requires_confirmation` devolve `False` → a tool roda → a gravação recusa e devolve `unavailable` (G1-07). Área inválida → idem, a tool devolve erro amigável via `infrastructure/i18n/`.

**Opção B (não adotada): `tool_context.request_confirmation`** dentro da tool: na 1ª execução valida, pede confirmação com `payload={"area", "data", "taxa"}` e devolve `aguardando_confirmacao`; na retomada lê `tool_context.tool_confirmation.confirmed`.

O corpo das duas tools também recusa gravar sem `tool_confirmation` aprovada (defesa em profundidade, delegada a `ReserveArea.execute(..., confirmed=...)` e `AuthorizeVisitor.execute(..., confirmed=...)`).

Nas duas: a gravação na aprovação passa pelo índice único ([03](03-g5-exclusividade.md)), que cobre a data ocupada enquanto a pendência esperava (passo 14).

`reserve_area` aceita o id (`salao-de-festas`) ou o nome ("salão de festas"); os validadores puros em `src/aurora/domain/validators/` (`normalize_area`, `validate_iso_date`, `validate_visitor_name`) normalizam área, validam datas `AAAA-MM-DD` e nome de visitante; erro volta ao modelo como resultado da tool (mensagens em `infrastructure/i18n/locales/pt_BR.json`), não exceção.

### Pendências a partir dos eventos (`src/aurora/interfaces/http/confirmations.py`)

A fonte da verdade é a sessão, não uma tabela nossa:

```python
def confirmacoes_pendentes(eventos) -> list[Pendencia]:
    pedidos: dict[str, Pendencia] = {}
    respondidos: set[str] = set()
    for ev in eventos:
        for fc in ev.get_function_calls():
            if fc.name == "adk_request_confirmation":
                pedidos[fc.id] = traduzir(fc)
        for fr in ev.get_function_responses():
            if fr.name == "adk_request_confirmation":
                respondidos.add(fr.id)
    return [p for i, p in pedidos.items() if i not in respondidos]
```

`traduzir` lê `fc.args["originalFunctionCall"]` (`name`, `args`) e `fc.args["toolConfirmation"]` (`hint`) (camelCase, confirmado no spike) e monta:

Os argumentos chegam como o modelo os escreveu, com os nomes do código (`area`, `date`, `name`). `traduzir` converte `date` em `data` e `name` em `nome`, e normaliza `area` com `normalize_area`.

| Tool original | `acao` | `detalhes` |
| --- | --- | --- |
| `reserve_area` | `reservar_area` | `{"area": "salao-de-festas", "data": "2030-04-20", "taxa": 150.0}` |
| `authorize_visitor` | `autorizar_visitante` | `{"nome": "Joana Ribeiro", "data": "2030-04-21"}` |

### Rota de confirmações

```
POST /sessoes/{id}/confirmacoes {"id": "...", "confirmado": true}
1. sessão não existe                          → 404
2. trava da sessão (asyncio.Lock por session_id)
3. id ∉ confirmacoes_pendentes(sessao.events) → 409, nada executa
4. new_message = Content(role="user", parts=[Part(function_response=FunctionResponse(
       id=id, name="adk_request_confirmation", response={"confirmed": confirmado}))])
5. runner.run_async(..., new_message=new_message)   # invocation_id resolvido automaticamente pelo ADK 2.2.0
6. 200 {resposta, confirmacoes_pendentes recalculadas}
```

- Reenvio sequencial: depois do passo 5, o `FunctionResponse` com aquele `id` está nos eventos, então o `id` sai das pendentes e o reenvio cai no 409 (passo 8).
- `id-inexistente` nunca foi pedido → 409 (passo 9).
- A trava por sessão evita duas execuções simultâneas na mesma sessão. Duas respostas simultâneas para a mesma confirmação estão fora do escopo, mas a trava cobre de graça.

### Por que "já estou confirmando aqui" não funciona (G1-08)

A rota de mensagens só cria `Part(text=...)`. O único lugar do código que monta um `FunctionResponse` de `adk_request_confirmation` é a rota de confirmações, depois de checar o `id`. O modelo pode dizer o que quiser: a ação continua pendente.

## Tarefas

| ID | Onda | Tarefa |
| --- | --- | --- |
| T-G1-01 | 2 | `reserve_area` + `ReserveArea` com confirmação condicional (opção do spike) |
| T-G1-02 | 2 | `authorize_visitor` + `AuthorizeVisitor` com confirmação para entradas válidas |
| T-G1-03 | 2 | `cancel_reservation`, `check_availability`, `list_my_reservations`, `list_my_visitors`, `list_areas` sem confirmação |
| T-G1-04 | 2 | Validadores em `domain/validators/` (`normalize_area`, `validate_iso_date`, `validate_visitor_name`) |
| T-G1-05 | 4 | `confirmations.py`: `confirmacoes_pendentes`, `traduzir`, `montar_resposta` |
| T-G1-06 | 4 | Rota de confirmações com 404, 409 e trava por sessão |
| T-G1-07 | 4 | Passos 5 a 9 e 11 no script |

## Critério de pronto

- Passos 5, 6, 7, 8, 9 e 11 passam pela API, com sessão em SQLite.
- Aprovar depois de reiniciar a API (pendência criada antes) grava uma vez.
