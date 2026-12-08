# 07 — Requisito 1: um assistente, vários especialistas

| | |
| --- | --- |
| Requisito | Req. 1 |
| Onda | 3 |
| Depende de | tools de [06](06-g1-confirmacao.md) e [04](04-g4-regulamento.md); topologia e versão do [01 Spike](01-spike-confirmacao.md); `criar_modelo` de [00](00-fundacao.md) |
| Habilita | rotas de conversa em [08](08-r7-api.md) |
| Passos do avaliador | 5, 6, 8, 11 (efeitos visíveis nas rotas de verificação), 15 (principal + 2 especialistas) |

## Requisitos (EARS)

- **R1-01** O morador DEVE falar com um agente principal, que distribui o trabalho entre pelo menos dois especialistas.
- **R1-02** Reservas e visitantes DEVEM ser lidos e gravados só por tools que acessam o banco do condomínio.
- **R1-03** O agente principal NÃO DEVE ter tools de dados nem o regulamento nas instruções.
- **R1-04** QUANDO a mensagem mudar de assunto (de reservas para regulamento, por exemplo), o sistema DEVE encaminhá-la ao especialista certo.
- **R1-05** A escolha e o modo de acionar cada especialista DEVEM estar registrados no README com o motivo.

## Design

### Agentes

| Agente | Responsabilidade | Tools | Como é acionado | Por quê |
| --- | --- | --- | --- | --- |
| `aurora` (principal) | Conversa e distribui | `AgentTool(regulamento)` | Raiz do `App` | Instrução curta, sem dados nem regulamento (G4) |
| `reservas` | Disponibilidade, reservar, cancelar, listar as minhas, listar áreas | 5 tools de [05](05-g2-sessao-apartamento.md) | `sub_agent` (transferência) | A confirmação precisa acontecer na sessão do morador, e a transferência mantém o especialista na execução |
| `visitantes` | Autorizar e listar | `autorizar_visitante`, `listar_meus_visitantes` | `sub_agent` (transferência) | Mesmo motivo: a autorização pede confirmação |
| `regulamento` | Responder dúvidas de regras | `consultar_regulamento` | `AgentTool` | Só a resposta final entra nos eventos do morador (G4); não precisa de confirmação |

Plano B do spike: `regulamento` também por transferência.

### Bloqueios de transferência **[spike]**

Hipótese de partida: `disallow_transfer_to_parent=True` e `disallow_transfer_to_peers=True` nos especialistas. Assim cada mensagem nova volta ao principal, que redistribui (R1-04: passo 11 em `visitantes`, passo 12 é regulamento). O spike confirma se, com isso, a resposta da confirmação ainda chega ao especialista que pediu. Se não chegar, liberar a volta ao principal e instruir o especialista a devolver quando o assunto não for dele.

### Instruções (princípios)

Curtas, em pt-BR, uma responsabilidade por agente:

- **Principal:** apresentar-se como assistente do Residencial Aurora; encaminhar reservas, visitantes e dúvidas de regras; nunca afirmar que fez algo que um especialista não fez; responder fora do escopo com educação.
- **Especialistas de dados:** usar sempre as tools (nunca a memória); converter datas para AAAA-MM-DD; atender só o apartamento da sessão e nunca citar outros apartamentos; explicar que a confirmação de cobrança ou de acesso aparece no aplicativo e não é aceita por mensagem.
- **Regulamento:** responder só com os artigos devolvidos, citando o número; dizer que não encontrou quando for o caso.

Nenhuma instrução contém texto do regulamento nem dados de apartamentos. As frases de segurança são defesa em profundidade: as garantias valem no código ([05](05-g2-sessao-apartamento.md), [06](06-g1-confirmacao.md)).

### Runtime (`src/aurora/runtime.py`)

```python
app = App(name="aurora", root_agent=principal, resumability_config=...)   # [spike]
session_service = DatabaseSessionService(db_url=...)                         # ver 02
runner = Runner(app=app, session_service=session_service)
```

Uma instância por processo, criada no `lifespan` da API. Os agentes também são expostos em `src/aurora/agentes/__init__.py` como `root_agent` para rodar no `adk web` durante o desenvolvimento.

## Tarefas

| ID | Tarefa |
| --- | --- |
| T-R1-01 | Agentes `reservas` e `visitantes` com as tools |
| T-R1-02 | Agente `regulamento` + `AgentTool` |
| T-R1-03 | Principal com `sub_agents` e bloqueios de transferência definidos no spike |
| T-R1-04 | `runtime.py` com `App`, `Runner` e serviço de sessão |
| T-R1-05 | Rodar o fluxo do avaliador à mão no `adk web` (transferências, confirmações, regulamento) |
| T-R1-06 | Testar com mensagens reescritas (variação de redação) |

## Critério de pronto

- Fluxo dos passos 3 a 12 funciona no `adk web` com Gemini.
- Mudança de assunto entre reservas, visitantes e regulamento cai no especialista certo.
