# 08 — Requisito 7: a API

> **Status:** Onda 1 — ✅ concluída · Onda 4 — ⏳ pendente.

| | |
| --- | --- |
| Requisito | Req. 7 e o contrato da API |
| Onda | 1 (rotas de verificação) e 4 (rotas de conversa) |
| Depende de | [02 G3](02-g3-persistencia.md) (verificação); [07](07-r1-agentes.md) e [06](06-g1-confirmacao.md) (conversa) |
| Habilita | [09 Validação](09-validacao-readme.md) |
| Passos do avaliador | 1 a 14 |
| Feature Design Doc | [fdd/04-api-http.md](fdd/04-api-http.md): dono dos contratos, fluxos, erros e observabilidade desta feature |

## Requisitos (EARS)

- **R7-01** A API DEVE responder em `http://localhost:8000`, com JSON em todas as rotas, seguindo exatamente o contrato do enunciado, tanto pelo Docker Compose (porta publicada em `127.0.0.1:8000` do host) quanto por `uv run aurora-api`.
- **R7-08** A API DEVE expor `GET /saude` (fora do contrato do enunciado) respondendo `200` só depois que o `lifespan` terminou, para `healthcheck` do Compose e probes do Kubernetes.
- **R7-09** QUANDO receber `SIGTERM` ou `SIGINT`, a API DEVE parar de aceitar requisições e terminar as que estão em andamento antes de sair.
- **R7-02** As rotas com `{session_id}` DEVEM responder `404` quando a sessão não existe.
- **R7-03** `POST /sessoes` DEVE responder `201` com `session_id`.
- **R7-04** As rotas de mensagens e de confirmações DEVEM responder `200` com `resposta` (string, vazia se a execução parou esperando confirmação) e `confirmacoes_pendentes` (todas as pendências da sessão; lista vazia se não houver).
- **R7-05** `GET /sessoes/{id}/eventos` DEVE devolver todos os eventos gravados, em ordem, com o conteúdo completo.
- **R7-06** As rotas de verificação DEVEM ler o banco direto, sem passar pelo modelo.
- **R7-07** Resultados de negócio (data indisponível, reserva não encontrada) NÃO DEVEM virar erro 5xx.

## Design

### Rotas

| Rota | Sucesso | Erros | Onda |
| --- | --- | --- | --- |
| `POST /sessoes` `{"apartamento"}` | `201 {"session_id"}` | `422` apartamento fora de `apartamentos` (comportamento livre; escolhido falhar) | 4 |
| `POST /sessoes/{id}/mensagens` `{"texto"}` | `200 {resposta, confirmacoes_pendentes}` | `404` | 4 |
| `POST /sessoes/{id}/confirmacoes` `{"id", "confirmado"}` | `200` mesmo formato | `404`, `409` | 4 |
| `GET /sessoes/{id}/eventos` | `200 [evento, ...]` | `404` | 4 |
| `GET /apartamentos/{n}/reservas` | `200 [{"codigo","area","data"}]` (só ativas, por data) | — | 1 |
| `GET /apartamentos/{n}/visitantes` | `200 [{"nome","data"}]` | — | 1 |

### Sessão e `user_id`

O ADK busca sessão por `(app_name, user_id, session_id)`, e as rotas só recebem `session_id`. Decisão: `user_id` fixo (`"morador"`) para todas as sessões; o apartamento fica só no state ([05](05-g2-sessao-apartamento.md)). Alternativa descartada: `user_id = apartamento` exigiria uma tabela extra para achar o `user_id` a partir do `session_id`.

### Enviar mensagem

```python
async with trava(session_id):                       # asyncio.Lock por sessão
    sessao = await obter_sessao_ou_404(session_id)
    msg = types.Content(role="user", parts=[types.Part(text=texto)])
    textos = []
    async for ev in runner.run_async(user_id=USER_ID, session_id=session_id, new_message=msg):
        if ev.is_final_response() and ev.content:
            textos += [p.text for p in ev.content.parts if p.text and not p.thought]
    sessao = await obter_sessao(session_id)          # recarrega para ler as pendências
    return {"resposta": "\n".join(textos), "confirmacoes_pendentes": confirmacoes_pendentes(sessao.events)}
```

A rota de confirmações reaproveita o mesmo laço, trocando a mensagem pelo `FunctionResponse` ([06](06-g1-confirmacao.md)).

### Eventos

`[ev.model_dump(mode="json", exclude_none=True, by_alias=True) for ev in sessao.events]`: o evento inteiro, com chamadas e respostas de tool, como o passo 12 confere.

### Erros

- Exceções das tools viram resultado de tool para o modelo; nunca sobem como 500.
- `429` do Gemini: retry com backoff no cliente do modelo ([00](00-fundacao.md)). Se esgotar, `503` com mensagem clara (e não 500 genérico).
- Um processo e um worker do uvicorn por container, e uma réplica: as travas por sessão são em memória, e o SQLite é um arquivo do volume local.

### Subida

`aurora-api` → `uvicorn aurora.interfaces.http.app:app --host $AURORA_HOST --port 8000` (`AURORA_HOST` vale `127.0.0.1` fora do container e `0.0.0.0` na imagem). Caminho oficial: `docker compose up`, que roda esse mesmo comando dentro do container e publica a porta só em `127.0.0.1:8000` do host. O `lifespan` (composition root) carrega a config, inicializa o banco do condomínio se não existir ([02](02-g3-persistencia.md)), carrega o índice do regulamento, injeta os adaptadores nos casos de uso e cria `Runner` e serviço de sessão. Ctrl+C encerra limpo (passo 13): no Compose ele vira `SIGTERM` para o container, com `stop_grace_period: 60s` para a requisição em andamento terminar.

## Tarefas

| ID | Onda | Tarefa |
| --- | --- | --- |
| T-R7-01 | 1 | `interfaces/http/app.py` (composition root + `lifespan`) e `routes.py` com as duas rotas de verificação delegando aos casos de uso |
| T-R7-02 | 1 | `interfaces/http/schemas.py` (Pydantic v2, campos EN com aliases PT-BR) de todas as rotas |
| T-R7-03 | 4 | `POST /sessoes` com state do apartamento |
| T-R7-04 | 4 | Rota de mensagens com trava por sessão |
| T-R7-05 | 4 | Rota de confirmações (com [06](06-g1-confirmacao.md)) |
| T-R7-06 | 4 | Rota de eventos |
| T-R7-07 | 4 | Tratamento de erros e retry do modelo |
| T-R7-08 | 1 | `GET /saude` e `AURORA_HOST` no `cli.py` |
| T-R7-09 | 4 | Teste de reinício pelo Compose: Ctrl+C (ou `docker compose stop`) e `docker compose up` de novo mantêm sessões e dados |

## Critério de pronto

- Passo 1 passa na Onda 1, subindo pelo `docker compose up`.
- Passos 2 a 14 passam no script na Onda 4, conferindo caminhos, campos e status.
