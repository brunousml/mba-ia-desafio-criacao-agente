# Plano da rodada de spike (Onda 0)

| | |
| --- | --- |
| Status | Concluído: `ModeloFalso`, Ollama e Gemini (`resultados.md`). Go em C4 confirmado em 09/12/2026 |
| Objetivo | Responder todos os itens **[spike]** do HLD, dos design docs e dos FDDs |
| Timebox | 1 dia (cerca de 8 h) |
| Hipótese, matriz S-1 a S-9 e go/no-go | [design/01](../01-spike-confirmacao.md). Este doc só diz **como e em que ordem** executar |

## Pré-requisitos

| Item | Situação em 08/12 |
| --- | --- |
| `uv` | instalado (0.11.8) |
| Ollama com `qwen3.8:27b-mlx` | instalado |
| `GOOGLE_API_KEY` em `.env` | **falta** (criar no AI Studio) |
| Projeto `uv` e pacote `aurora` | **falta** ([design/00](../00-fundacao.md), T-F-01 a T-F-06) |

## Estratégia

1. **Ler antes de rodar.** Parte das perguntas se responde no código do ADK instalado em `.venv/`, sem gastar cota.
2. **Varrer combinações com um modelo falso.** Um `BaseLlm` roteirizado, que devolve sempre as mesmas chamadas de função, testa `Runner`, retomada e persistência de forma determinística. Separa "o ADK não retomou" de "o modelo errou a tool". Se o ADK não permitir isso, usar Gemini direto e contar com menos combinações.
3. **Confirmar com Gemini.** Só o resultado obtido com Gemini fecha o go/no-go.

## Blocos

| Bloco | Tempo | O que fazer | Portão para seguir |
| --- | --- | --- | --- |
| **B0 Fundação** | 1h | T-F-01 a T-F-06; anotar ID do modelo e limites do free tier | Tool de soma chamada pelo Gemini |
| **B1 Leitura do ADK** | 1h | T-S-01 e as perguntas "leitura" abaixo | Forma de pedir e responder confirmação anotada |
| **B2 Montagem** | 1h30 | T-S-02, T-S-03, modelo falso e script que roda a matriz | S-1 passa em memória ou falha de forma reproduzível |
| **B3 Retomada** | 2h | S-1 a S-6 em SQLite, na ordem de variáveis do design/01 | Uma combinação passa S-1 a S-6 |
| **B4 Isolamento e concorrência** | 1h | S-7, S-8 e S-10 a S-12 | S-7 e S-8 passam; S-10 a S-12 têm resultado anotado |
| **B5 Gemini e Ollama** | 1h | Repetir a combinação vencedora com Gemini (3 vezes S-1, S-2, S-3); S-9 | Go/no-go decidido |
| **B6 Registro** | 30min | Preencher saídas e atualizar docs (T-S-05) | Nenhum **[spike]** sem resposta ou sem dono |

**Ponto de controle:** se em 5h de trabalho nenhuma combinação passar S-1 e S-3, parar de variar versão e decidir entre plano B e plano C.

## Cenários adicionais

Cobrem pendências dos FDDs que a matriz S-1 a S-9 não testa.

| # | Cenário | O que registrar | Doc afetado |
| --- | --- | --- | --- |
| S-10 | Mensagem nova com pendência aberta, depois aprovar | Se a pendência continua válida ou é abandonada; nada pode executar sem aprovação | fdd/03, fdd/04 |
| S-11 | Modelo falha na retomada, **antes** de a tool executar | Se a resposta já foi gravada. Se sim, a pendência some sem executar (pior caso) | fdd/03 |
| S-12 | Duas confirmações disparadas pela mesma sessão ao mesmo tempo | Quantas vezes a tool executa sem a nossa trava | fdd/03 |

## Perguntas fora da matriz

| Pergunta | Como responder | Bloco | Doc afetado |
| --- | --- | --- | --- |
| `DatabaseSessionService` repassa `connect_args` ao engine? URL e driver? | leitura + S-8 | B1, B4 | design/02, fdd/02 |
| `tool_context` some da declaração enviada ao modelo? | imprimir a declaração | B2 | fdd/01 |
| State com o apartamento persiste e é lido pela tool após reinício? | incluir em S-3 | B3 | design/05, fdd/01 |
| Tool síncrona roda no event loop ou em thread? | log da thread dentro da tool | B4 | fdd/02 |
| Texto devolvido ao modelo quando a confirmação é negada | eventos de S-2 | B3 | fdd/03 |
| Aliases de `model_dump(by_alias=True)` nos eventos | dump de S-1 | B3 | fdd/04 |
| Opções de retry e classes de erro do `google-genai` | leitura | B1 | design/00, fdd/04 |
| O ADK emite spans OTel por modelo e tool? | leitura (não bloqueia) | B1 | hld, fdd/01, 03, 04 |
| Latência por mensagem | medir em B5 e trocar a meta proposta (p95 < 15 s) | B5 | hld §1 |

## Onde fica e o que sobra

```
spike/                 # raiz do repo, descartável
  agentes.py  api.py  modelo_falso.py  matriz.py
docs/design/spike/
  resultados.md        # uma linha por cenário e combinação
```

- `resultados.md` registra: combinação (versão, bloqueios, retomada, modelo), cenário, passou ou falhou, evidência (trecho do evento ou erro).
- `spike/` sai do repo antes da entrega. Só as funções que listam pendências e montam a resposta migram para `src/aurora/interfaces/http/confirmations.py`.
- Bancos do spike em `var/spike/`, apagados entre combinações para uma não contaminar a outra.

## Critério de encerramento

- Go/no-go do design/01 decidido, com versão do ADK e topologia fixadas no `pyproject.toml`.
- Tabela de saída do design/01 preenchida.
- Cada item **[spike]** substituído pelo resultado. Conferir com `grep -rn "\[spike" docs/`.

## Atenção

O go do design/01 não exige **S-6** (o principal voltar a responder depois de uma transferência), mas o requisito R1 depende disso. Recomendo tratar S-6 como obrigatório.
