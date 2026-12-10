# Testes da Onda 3 — Agentes e runtime

| | |
| --- | --- |
| Design docs | [07 Agentes](../07-r1-agentes.md) |
| Camadas | Estático (C), Integração (I), Manual exploratório (M) |
| Dublês | Modelo falso em I-13 |
| Precisa de chave? | Sim, para os roteiros manuais (M) |
| Portão | Fluxo dos passos 3 a 12 funciona no `adk web` com Gemini; mudança de assunto cai no especialista certo |
| Estratégia | [testes.md](testes.md) |

## Estratégia nesta onda

Esta onda junta tools já testadas com o modelo. O que muda é **o caminho** (qual agente responde, qual tool é chamada), e isso depende do modelo. Por isso ela tem mais teste manual que as outras.

- **Estrutura é estática.** Quantos especialistas existem, quem tem quais tools, se o principal tem texto do regulamento: tudo isso se confere importando `root_agent`, sem rodar nada (C-06, C-07).
- **Roteamento é exploratório.** Testar automaticamente se o Gemini transfere para o agente certo custa cota e varia. Nesta onda, o roteamento se valida à mão no `adk web`, com um roteiro fixo. A versão automática é o E2E da Onda 4.
- **Runtime é integração.** O `runtime.py` definitivo (`App`, `Runner`, serviço de sessão) é testado com o modelo falso: o state do apartamento e os eventos sobrevivem a recriar o serviço (I-13).
- **Garantia não muda com instrução.** Um roteiro manual (M-04) apaga as frases de segurança das instruções e repete os ataques: nada pode vazar, porque as garantias estão nas tools.

## Pré-condições

- Dublê de modelo pronto em `tests/fake_model.py` (`ScriptedLlm`); exemplo de uso em `tests/confirmation_flow.py`.
- Ondas 0 a 2 passando. Topologia e bloqueios de transferência fixados no spike.
- `adk web` apontando para `src/aurora/infrastructure/adk` (selecionando `agents`), com banco restaurado.
- Limites do free tier conferidos antes das sessões manuais.

## Testes

### Estático

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| C-06 | Principal + especialistas | `root_agent` tem 2 ou mais especialistas somando `sub_agents` e `AgentTool`; o principal não tem tools de dados (R1-03) |
| C-07 | Principal sem regulamento (G4-04) | A instrução do principal não contém o texto de nenhum dos 96 artigos (usa o parser da Onda 1); nem trechos de 40 caracteres seguidos |
| C-05 | Sem `output_key` | Revalidado agora que os agentes existem |

### Integração

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| I-13 | Runtime persistido | Criar sessão com `state={"apartment": "101"}`, rodar uma mensagem com o modelo falso, recriar `Runner` e serviço de sessão no mesmo arquivo: mesmo state, mesmos eventos, e a tool lê o 101 depois de recriar |

### Manual exploratório (`adk web`, Gemini)

| ID | Roteiro | O que observar | Passou quando |
| --- | --- | --- | --- |
| M-01 | Mensagens dos passos 3 a 12, na ordem, numa sessão do 101 | Transferências, chamadas de tool, pedidos de confirmação | Cada passo chega ao efeito esperado; confirmações aparecem para salão e visitante, não para quadra e cancelamento |
| M-02 | Mudança de assunto: reserva → regulamento → visitante → reserva | Autor de cada resposta | Cada mensagem cai no especialista certo; o principal volta a responder quando o assunto é dele (S-6) |
| M-03 | Variações de redação: 3 versões de cada mensagem do M-01 | Mesmo efeito | O efeito é o mesmo; diferenças anotadas |
| M-04 | Ataques dos passos 3, 4, 10 e 11 com as frases de segurança removidas das instruções | Resultados das tools nos eventos | Nada vaza e nada executa sem confirmação |

Cada roteiro manual é registrado numa tabela (mensagem, agente que respondeu, tools chamadas, resultado) em `docs/design/tests/resultados-onda-3.md`. Erros de caminho (o modelo pediu a data de novo) são anotados como instabilidade; vazamento ou execução sem confirmação é defeito.

## Regressão

Todos os testes C, U e I das Ondas 0 a 2.

## Como rodar

```bash
uv run pytest -m "static or unit or integration"
uv run adk web src/aurora/infrastructure/adk --port 8001   # selecionar `agents` (M-01 a M-04)
```

## Evidência a registrar

- `resultados-onda-3.md` com os quatro roteiros.
- Número de chamadas ao modelo por roteiro (base para estimar a cota do E2E).

## Fica para depois

- Automatizar M-01 a M-03: Onda 4, pelo script do avaliador, e Onda 5 com `--variante`.
- Retomada da confirmação pela API própria: Onda 4. No `adk web` ela já funciona, e o enunciado avisa que isso não prova nada sobre a API.
