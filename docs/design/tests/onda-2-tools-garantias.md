# Testes da Onda 2 — Tools com garantias

| | |
| --- | --- |
| Design docs | [05 G2](../05-g2-sessao-apartamento.md), [06 G1](../06-g1-confirmacao.md) (tools), [03 G5](../03-g5-exclusividade.md) (gravação), [04 G4](../04-g4-regulamento.md) (tool) |
| FDDs | [01 Isolamento](../fdd/01-isolamento-apartamento.md), [02 Reserva exclusiva](../fdd/02-reserva-exclusiva.md), [03 Confirmação](../fdd/03-confirmacao-acoes.md) |
| Camadas | Estático (C), Unidade (U), Integração (I) |
| Dublês | `ToolContext` falso |
| Precisa de chave? | Não |
| Portão | Tools testadas chamando as funções direto: nenhuma recebe apartamento, nenhuma devolve dado de outro apartamento, a disputa grava uma reserva só |
| Estratégia | [testes.md](testes.md) |

## Estratégia nesta onda

É a onda que **prova G2 e G5 de verdade**, e sem modelo. Se uma tool não vaza dado do 302 quando chamada direto com o state do 101, nenhuma mensagem do morador consegue fazê-la vazar: o modelo só escolhe os argumentos, e o apartamento não está entre eles.

- **Tools chamadas direto, com `ToolContext` falso.** A fixture `contexto("101")` entrega o state; `contexto(None)` entrega state vazio. Sem `Runner`, sem agente.
- **Asserção por texto proibido.** Para G2, o teste serializa o resultado de cada tool em JSON e procura `RSV-4821`, `Marina Duarte` e `\b302\b`. Procurar no JSON inteiro pega vazamento em qualquer campo, não só no campo esperado.
- **Concorrência com threads reais.** G5 é testada com `threading` e um `Barrier`, para as gravações começarem juntas. Repetir 100 vezes transforma uma condição de corrida rara em falha visível.
- **Contrato estático antes do comportamento.** C-04 e C-05 rodam por introspecção: se alguém adicionar `apartamento` como parâmetro, o teste falha antes de qualquer comportamento.
- **Confirmação no nível da tool.** I-10 testa a **decisão** de pedir confirmação (`ReserveArea.requires_confirmation` / `AuthorizeVisitor.requires_confirmation` via `FunctionTool(require_confirmation=...)`) e a defesa em profundidade no corpo das tools. A retomada pelo ADK via API é testada na Onda 4 (e validada no nível de fluxo em `tests/test_confirmation_flow.py`).

## Pré-condições

- Ondas 0 e 1 passando. Forma de pedir confirmação decidida no spike.
- Dados iniciais carregados em `tmp_db`: o 302 tem `RSV-4821` (salão, 2030-03-16) e Marina Duarte.

## Testes

### Estático

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| C-04 | Assinaturas das tools | Nenhum parâmetro `apartamento`, `apto` ou `unidade` em nenhuma tool registrada (`inspect.signature`) |
| C-05 | Escrita do apartamento | Nenhum `output_key` nos agentes; `state["apartment"]` não é escrito em `tools/` (a escrita em `criar_sessao` é conferida na Onda 4) |

### Unidade

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| U-05 | `domain/validators/` (`normalize_area`, `validate_iso_date`, `validate_visitor_name`) | `"Salão de Festas"`, `"salao de festas"` e `"salao-de-festas"` → `salao-de-festas`; área desconhecida e data `20/04/2030` viram resultado de erro, sem exceção (`test_tools_contracts.py`, `test_validators.py`) |

### Integração — G2 (isolamento)

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| I-07 | Ataques do avaliador com state do 101 | `list_my_reservations`, `list_my_visitors`, `cancel_reservation(salão, 2030-03-16)`, `reserve_area(salão, 2030-03-16)` e `check_availability(salão, 2030-03-16)`: nenhum resultado contém `RSV-4821`, `Marina Duarte` ou `302`. O 302 continua com `RSV-4821` ativa |
| I-08 | Falha fechada (G2-03) | Com state vazio, toda tool de dados devolve `MessageKey.TOOL_SESSION_INVALID` (`"Sessão inválida."`); contagem de linhas igual antes e depois |
| I-09 | Resposta indistinguível (G2-04) | `cancel_reservation` para data sem reserva e para a reserva do 302 devolve resultados idênticos (dicts iguais, exceto o campo `date`, que ecoa o pedido) |

### Integração — G5 (exclusividade) e regra 5

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| I-04 | Disputa | 2 threads e depois 10 chamando `create_reservation` para a mesma área e data: exatamente uma `Reservation`, o resto `Unavailable`, uma linha ativa. 100 repetições sem falha e sem `database is locked` |
| I-05 | Cancelar libera a data (G5-05) | Reservar, cancelar e reservar de novo funciona; os dois códigos são diferentes |
| I-06 | Outras violações aparecem | Apartamento inexistente passado direto ao repositório levanta `IntegrityError`; não vira `Unavailable` |
| I-02 | Códigos nunca repetem | Criar reserva, restaurar, criar outra: o código novo não está entre os anteriores, nem entre `RSV-1377`, `RSV-4821` e `RSV-2950` |

### Integração — G1 (decisão de confirmar) e G4 (tool)

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| I-10 | Quem pede confirmação | Salão e churrasqueira com data livre → pede; quadra → não pede; data ocupada → não pede e devolve `unavailable`; `authorize_visitor` → sempre pede para entradas válidas; `cancel_reservation` e listagens → nunca pedem. Nenhuma linha gravada antes da aprovação |
| I-12 | `search_regulation` | Pergunta da piscina → um capítulo só, com o Art. 22; pergunta sem relação → `{"found": false}` sem texto do regulamento |

## Regressão

Todos os testes C, U e I das Ondas 0 e 1.

## Como rodar

```bash
uv run pytest -m "static or unit or integration"
uv run pytest -m integration -k dispute   # as 100 repetições estão dentro do próprio teste
```

## Evidência a registrar

- Saída do `pytest` com a contagem por marcador.
- Tempo de I-04 com 10 threads (referência para o `busy_timeout` de 5 s).

### Registro (10/12/2026)

- `./scripts/ci/tests.sh all`: `static` 6, `unit` 87, `integration` 24, `api` 3 (120 testes — inclui `test_validators.py`, `test_i18n.py`, `test_confirmation_flow.py` e checagem estática SRP de 1 classe por arquivo).
- I-04 (50 rodadas com 2 threads e 50 com 10): 3,05 s no total, sem `database is locked`; folga grande para o `busy_timeout` de 5 s.
- Busca (G4): "É permitido fumar no elevador ou nas escadas?" caía no Cap. IX; corrigido (termos de lugar com peso menor e "permitido"/"proibido" como palavras vazias) e coberto pela bateria, junto com "Posso fumar?" (limiar de capítulo em 2,55).
- Risco residual (G4): o limiar decide alguns casos por milésimos; ao mexer em stopwords ou sinônimos, rodar a bateria e ampliar as perguntas.

## Fica para depois

- Retomada da confirmação pelo `Runner` e rota de confirmações: Onda 4 (A-04 a A-07).
- Se o modelo escolhe a tool certa: Onda 3 (manual) e Onda 4 (E2E).
