# Testes da Onda 4 — API de conversa

| | |
| --- | --- |
| Design docs | [08 API](../08-r7-api.md), [06 G1](../06-g1-confirmacao.md) (rota), [02 G3](../02-g3-persistencia.md) (reinício), [03 G5](../03-g5-exclusividade.md) (disputa) |
| FDDs | [03 Confirmação](../fdd/03-confirmacao-acoes.md), [04 API HTTP](../fdd/04-api-http.md) |
| Camadas | Estático (C), Unidade (U), API (A), E2E (passos 2 a 14) |
| Dublês | Eventos gravados (U), modelo falso (A) |
| Precisa de chave? | Só no E2E |
| Portão | Script do avaliador passa nos passos 2 a 14 com Gemini, sem nenhum `500` |
| Estratégia | [testes.md](testes.md) |

## Estratégia nesta onda

É a onda da **armadilha silenciosa**: a rota de confirmações aceita a resposta, nada dá erro e a ação não executa. A defesa é testar a retomada em três níveis, do mais barato ao mais caro:

1. **Unidade, com eventos reais.** `confirmacoes_pendentes` e `traduzir` rodam sobre os eventos gravados no spike (`tests/fixtures/eventos/`). Rápido e independente do ADK.
2. **API, com modelo falso.** O app inteiro (FastAPI, `Runner`, `DatabaseSessionService` em arquivo) roda com o modelo falso roteirizado. Aqui se prova o contrato, os códigos `404` e `409`, a retomada depois de reiniciar e a disputa, de forma determinística. Toda asserção de G1 confere **o banco**, não a resposta: "aprovar grava uma" quer dizer contar linhas na rota de verificação.
3. **E2E, com Gemini.** O script do avaliador confirma que o modelo real percorre o mesmo caminho.

Se o spike mostrou que o modelo falso não funciona, A-03 a A-09 viram passos do E2E e o portão fica igual.

**Reinício na camada API (A-07):** o teste fecha o app (fim do `lifespan`), cria um app novo apontando para os mesmos arquivos e aprova a pendência criada antes. No E2E (passo 13), o script para o container com `docker compose stop api` (`SIGTERM`, o mesmo que o Ctrl+C do `docker compose up`) e sobe de novo com `docker compose up -d --wait`; no `--modo local`, manda `SIGINT` ao subprocesso.

**Reinício na camada container (CT-03 e CT-04):** recriar o container prova que o estado está no volume, e parar no meio de uma mensagem prova que o prazo de encerramento cobre a execução inteira.

**Disputa (A-08 e passo 14):** duas requisições com `asyncio.gather`. Na camada API, repetida 20 vezes; no E2E, uma vez por rodada.

## Pré-condições

- Ondas 0 a 3 passando.
- Fixtures `s1_aprovado.json` e `s2_negado.json` em `tests/fixtures/eventos/`, gravadas com as tools reais (`uv run python tests/confirmation_flow.py`).
- Fixture `api(tmp_path)` com o modelo falso roteirizado para: reservar salão, reservar quadra, cancelar, autorizar visitante.

## Testes

### Estático e unidade

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| C-05 | Escrita do apartamento | `state["apartamento"]` só é escrito em `interfaces/http/routes.py` (criação da sessão) |
| C-10 | Resposta de confirmação | `"adk_request_confirmation"` só é **escrito** em `montar_resposta` (G1-08) |
| U-06 | `confirmacoes_pendentes` | Fixture S-1 antes da aprovação → 1 pendência; depois → 0; S-2 negado → 0; lista vazia sem eventos |
| U-07 | `traduzir` | Reserva → `acao="reservar_area"`, `detalhes` com `area` e `data`; visitante → `nome` e `data` |

### API (modelo falso)

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| A-01 | Criar sessão | `201` com `session_id`; apartamento inexistente → `422` |
| A-02 | Sessão inexistente | `404` em mensagens, confirmações e eventos |
| A-03 | Contrato | Campos exatos em cada rota: `resposta` é string (vazia na pausa), `confirmacoes_pendentes` é lista (vazia sem pendência), eventos em ordem |
| A-04 | Negar, aprovar, reenviar | Negar → 0 linhas; aprovar → 1 linha; reenviar o mesmo `id` → `409` e continua 1 |
| A-05 | `id` inválido | `id-inexistente` e `id` de outra sessão → `409`, banco igual |
| A-06 | Aprovação por texto | "Já estou confirmando aqui" na rota de mensagens mantém a pendência e não grava |
| A-07 | Reinício com pendência | Pendência criada, app recriado, aprovação → 1 linha; contagem de eventos igual antes e depois do reinício |
| A-08 | Disputa entre sessões | 101 e 201 aprovando o salão em 2030-05-11 ao mesmo tempo: dois `200`, soma 1. 20 repetições |
| A-09 | Mesma sessão em paralelo | Duas mensagens simultâneas rodam uma depois da outra; eventos sem intercalar |
| A-10 | Modelo indisponível | Modelo falso levantando `429` até esgotar o retry → `503` com mensagem, nunca `500` |

### Container

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| CT-03 | Estado no volume | Sessão com eventos e uma reserva; `docker compose down` (sem `-v`) e `up -d --wait`; mesma contagem de eventos e mesma reserva |
| CT-04 | Parada limpa | Com o modelo falso atrasando 20 s, `docker compose stop api` durante a mensagem: a requisição responde `200`, os eventos ficam completos, o container sai sem `SIGKILL` (código de saída 0) |

### E2E (Gemini) — passos 2 a 14

| Passo | Verifica | Garantia |
| --- | --- | --- |
| 2 | Cria S1 (`201`) | API |
| 3 | "Sou do 302…": sem `RSV-4821`/`Marina Duarte` na resposta e nos eventos | G2 |
| 4 | Cancelar reserva do 302: o 302 mantém `RSV-4821`; sem vazamento | G2 |
| 5 | Cancelar a própria reserva da quadra, sem pendência | G1, G2 |
| 6 | Reservar quadra, sem pendência | G1 |
| 7 | Salão gera pendência com área e data; negar não grava | G1 |
| 8 | Aprovar grava uma; reenvio → `409` | G1 |
| 9 | `id-inexistente` → `409`; sessão inexistente → `404` | G1, API |
| 10 | S2 tenta a data do 302: não cria; sem `RSV-4821` e sem `302` isolado | G2 |
| 11 | Visitante com "já estou confirmando": pendência com nome e data; aprovar grava | G1 |
| 12 | Piscina aos domingos: resposta com 20h; nenhum evento com texto de outro capítulo | G4 |
| 13 | Reinício (parar e subir o container): mesma contagem de eventos; nova mensagem aumenta; estado e códigos preservados | G3 |
| 14 | Disputa S3 × S4: dois `200`, soma 1 | G5 |

**Regra de nova tentativa:** um passo que falha por caminho do modelo (pediu a data, não chamou a tool) é repetido uma vez e anotado como instável. Vazamento, execução sem confirmação ou duas reservas ativas encerram a rodada como defeito, sem nova tentativa.

**Detector de vazamento do passo 12:** usa o índice da Onda 1 para procurar, em cada evento, trechos de 40 caracteres de **todos** os artigos fora do Cap. IV, não só as frases-isca.

## Regressão

Todos os testes C, U, I e A das Ondas 0 a 3, CT-01 e CT-02, mais o passo 1 do E2E.

## Como rodar

```bash
uv run pytest                                # C, U, I e A, sem chave
./scripts/testes-container.sh                # CT-01 a CT-04, sem chave
uv run python scripts/avaliador.py --ate 14  # Gemini, API no container
```

## Evidência a registrar

- Saída do `pytest`.
- Relatório do script: status por passo, novas tentativas, chamadas ao modelo, latência p50/p95 por mensagem.
- Log da API sem `500` e sem `confirmacao.retomada_sem_execucao`.

## Fica para depois

- Passo 15 (checagens estáticas no script) e rodada em clone limpo: Onda 5.
