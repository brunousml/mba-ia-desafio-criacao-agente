# 01 — Spike da confirmação

| | |
| --- | --- |
| Requisito | Tira o risco da Garantia 1 antes de construir o resto (atravessa R1, G1, G3 e R7) |
| Onda | 0 |
| Depende de | [00 Fundação](00-fundacao.md) |
| Habilita | [02](02-g3-persistencia.md) (config de sessão), [05](05-g2-sessao-apartamento.md), [06](06-g1-confirmacao.md), [07](07-r1-agentes.md), [08](08-r7-api.md) |
| Timebox | 1 dia |

## Por que existe

O enunciado avisa que a falha mais cara é silenciosa: a rota aceita a resposta, nenhum erro aparece e a ação não executa. A retomada depende de a resposta chegar ao agente que pediu a confirmação, e quem escolhe esse agente é o `Runner`. Essa escolha muda com a versão do ADK, a topologia, os bloqueios de transferência, a retomada do `App` e o serviço de sessão. Uma combinação que funciona em memória pode falhar com SQLite.

Nenhum outro doc pode ser fechado sem saber: **qual versão, qual topologia e qual formato de resposta funcionam juntos.**

## Hipótese

Com ADK 2.2.0, `DatabaseSessionService` em SQLite, `App` com retomada ligada e topologia mista (especialista por transferência + `AgentTool`), uma API FastAPI própria consegue:

1. mostrar a pendência a partir dos eventos da sessão;
2. devolver a resposta do morador ao ADK;
3. executar a tool uma única vez ao aprovar e nada ao negar;
4. fazer isso também **depois de reiniciar a API** com a pendência criada antes.

## Montagem mínima

- `principal` (LlmAgent) com `sub_agents=[especialista]` e `tools=[AgentTool(consulta)]`.
- `especialista` com uma tool `gravar(area, data)` que pede confirmação e grava uma linha numa tabela SQLite de teste.
- `consulta`: agente com uma tool que devolve um texto fixo.
- API com três rotas: criar sessão, enviar mensagem, responder confirmação. Mais `GET` dos eventos e da tabela de teste.

### Mecanismo do ADK a validar **[spike]**

Consultar a doc oficial de confirmação de ações e o código do ADK (context7) antes de codar. O que se espera encontrar:

- Duas formas de pedir confirmação: `FunctionTool(func, require_confirmation=True | callable)` ou `tool_context.request_confirmation(hint=..., payload=...)` dentro da tool, lendo `tool_context.tool_confirmation` na segunda execução.
- O pedido aparece nos eventos como uma chamada de função `adk_request_confirmation`, com `id` próprio e, nos argumentos, a chamada original (nome e args da tool) e a confirmação (hint, payload).
- O cliente responde com uma mensagem de papel `user` contendo um `FunctionResponse` com o **mesmo `id`**, `name="adk_request_confirmation"` e `response={"confirmed": true|false}`.
- Com a retomada ligada no `App`, pode ser preciso passar o `invocation_id` da execução pausada para `runner.run_async`.

## Matriz de testes

Tudo com Gemini e `DatabaseSessionService` em SQLite.

| # | Cenário | Esperado |
| --- | --- | --- |
| S-1 | Pedir, aprovar | A tool executa 1 vez; linha gravada |
| S-2 | Pedir, negar | Nada gravado; agente responde normalmente |
| S-3 | Pedir, **reiniciar a API**, aprovar | A tool executa 1 vez |
| S-4 | Após S-1, reenviar a mesma resposta | Nossa camada detecta que não está pendente (vira o 409 em [06](06-g1-confirmacao.md)); nada executa |
| S-5 | Mensagem nova depois da confirmação | Responde normalmente (sessão não fica travada) |
| S-6 | Após transferência, assunto que é do principal | O principal (ou quem a topologia definir) responde |
| S-7 | Pergunta para o `AgentTool` | Nos eventos do pai, só a chamada e a resposta final do `AgentTool`; nada dos eventos internos dele |
| S-8 | Duas sessões aprovando ao mesmo tempo | As duas respondem; nenhum `database is locked` no SQLite de sessões |
| S-9 | S-1 e S-2 com Ollama | Informativo, não bloqueia |

### Variáveis a combinar, nesta ordem

1. Topologia mista + `disallow_transfer_to_parent=True` e `disallow_transfer_to_peers=True` nos especialistas. Hipótese: cada mensagem nova começa no principal, o que resolve S-6, mas precisa ver se a resposta da confirmação ainda chega ao especialista (S-1, S-3).
2. Mesma topologia sem os bloqueios (especialista pode devolver ao principal).
3. Retomada do `App` ligada × desligada.
4. ADK 2.2.0 → 2.9.1 → mais nova da série 2, só se as combinações acima falharem.

## Go / no-go

- **Go:** S-1 a S-5, S-7 e S-8 passam. Fixar versão e topologia no `pyproject.toml` e neste doc.
- **Plano B (topologia):** tudo por transferência, incluindo o regulamento. Implica revisar [04](04-g4-regulamento.md): a tool do regulamento passa a gravar o resultado na sessão do morador, então o "só um capítulo" vira a única defesa da G4.
- **Plano C (último recurso, decisão do autor):** confirmação em duas fases feita por nós (a tool grava a pendência numa tabela própria; a rota executa a ação direto no repositório). Cumpre as garantias, mas foge do mecanismo do ADK que o curso pede e a execução não aparece como evento de tool.
- Se o timebox de 1 dia estourar, parar e reavaliar a topologia antes de insistir.

## Saída (preencher ao fim do spike)

| Item | Resultado |
| --- | --- |
| Versão do ADK fixada | _a preencher_ |
| Topologia e bloqueios de transferência | _a preencher_ |
| Retomada do `App` | _a preencher_ |
| Forma de pedir confirmação (`require_confirmation` ou `request_confirmation`) | _a preencher_ |
| Formato exato do `FunctionResponse` e se exige `invocation_id` | _a preencher_ |
| Nomes dos campos em `adk_request_confirmation` (camelCase ou snake_case) | _a preencher_ |
| Como passar WAL e tempo de espera ao `DatabaseSessionService` | _a preencher_ |

## Tarefas

| ID | Tarefa |
| --- | --- |
| T-S-01 | Ler doc oficial e código do ADK sobre confirmação (context7) |
| T-S-02 | Montar os três agentes mínimos e a tabela de teste |
| T-S-03 | API mínima com `Runner` + `DatabaseSessionService` |
| T-S-04 | Rodar S-1 a S-9 em cada combinação até achar a que passa |
| T-S-05 | Preencher a tabela de saída e atualizar os docs marcados **[spike]** |

O código do spike é descartável, mas a função que lista pendências a partir dos eventos e a que monta a resposta para o ADK são reaproveitadas em `src/aurora/api/confirmacoes.py`.
