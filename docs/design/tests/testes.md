# Estratégia de testes — Residencial Aurora

| | |
| --- | --- |
| Status | Concluído (Ondas 0 a 5 implementadas e passando) |
| Fontes | Critérios de aceite dos [FDDs](../fdd/README.md), [design/09](../09-validacao-readme.md), [plano do spike](../spike/README.md) |
| Arquivos por onda | [Onda 0](onda-0-fundacao-risco.md) · [Onda 1](onda-1-dados-conhecimento.md) · [Onda 2](onda-2-tools-garantias.md) · [Onda 3](onda-3-agentes-runtime.md) · [Onda 4](onda-4-api-conversa.md) · [Onda 5](onda-5-validacao-entrega.md) |

Este arquivo define **as camadas, os dublês e as regras**. Cada arquivo de onda diz **quais testes rodam naquela onda**, com o critério de passagem e o portão.

O enunciado e o HLD deixam **testes automatizados fora do escopo**: nada aqui é cobrado na entrega. Os testes existem para o autor provar as cinco garantias antes do avaliador.

## Princípios

1. **Garantia se prova sem LLM sempre que possível.** O modelo é lento, gasta cota e varia a cada execução; as garantias moram no código. Só o E2E usa Gemini.
2. **Banco real, nunca simulado.** G2 e G5 dependem do SQL (filtro por apartamento, índice único parcial, `BEGIN IMMEDIATE`). Um banco falso provaria só o falso.
3. **Falha de garantia não é instabilidade.** No E2E, o modelo pode errar o caminho (pedir a data de novo, não chamar a tool). Isso é instabilidade e admite uma nova tentativa. Já um vazamento de `RSV-4821`, uma ação executada sem confirmação ou duas reservas ativas, **mesmo uma única vez**, é defeito: a garantia não pode depender do modelo.
4. **Regressão acumulada.** Cada onda roda todos os testes automáticos das ondas anteriores (camadas C, U, I e A). O E2E roda nos portões.
5. **`dados/` nunca é escrito.** Os testes copiam os dados para um diretório temporário ou leem direto; C-02 confere.

## Pirâmide

```
                    /\
                   /E2E\           Gemini real · 15 passos do avaliador · minutos · gasta cota
                  /------\
                 /  API   \        FastAPI + Runner + DatabaseSessionService + modelo falso · segundos
                /----------\
               / Integração \      SQLite real em arquivo temporário + tools · segundos
              /--------------\
             /    Unidade     \    funções puras · milissegundos
            /------------------\
           /   Estático (C)     \  introspecção, grep, git · não executa o fluxo
          /----------------------\
```

| Camada | Prefixo | Cenários | Dublês | Precisa de chave? | Quando roda |
| --- | --- | --- | --- | --- | --- |
| Estático | C | 11 | nenhum | não | a cada mudança |
| Unidade | U | 7 | eventos gravados (fixture) | não | a cada mudança |
| Integração | I | 13 | `ToolContext` falso | não | a cada mudança |
| API | A | 11 | modelo falso (`BaseLlm` roteirizado) | não | antes de commit |
| E2E | E | 15 passos | nenhum | sim (Gemini) | portão de onda e entrega |

A contagem é de cenários, não de funções de teste. A pirâmide não afina de forma perfeita: há mais cenários de integração que de unidade porque G2 e G5 só se provam com o banco real.

Fora da pirâmide, com papel definido:

| Tipo | Prefixo | Papel | Onda |
| --- | --- | --- | --- |
| Spike | S | Experimento descartável que decide versão do ADK e topologia | 0 |
| Fumaça | SM | Provar que o ambiente funciona (modelo responde, tool é chamada) | 0 |
| Manual exploratório | M | Ver transferências e confirmações no `adk web`, testar redação | 3 |
| Container | CT | Provar que a imagem e o Compose sustentam o contrato e as garantias (porta, volume, sinal de parada, segredos fora da imagem). Precisa de Docker; não usa chave | 0, 1, 4 |

## Dublês

| Dublê | Substitui | Usado em | Por quê |
| --- | --- | --- | --- |
| `ToolContext` falso | contexto do ADK | I | Chama a tool direto, com `state={"apartment": "101"}` ou vazio, sem `Runner` |
| Modelo falso | Gemini | A, S | Devolve sempre as mesmas chamadas de função. Separa "o ADK não retomou" de "o modelo errou a tool" (confirmado no spike: ADK 2.2.0 aceita subclasse de `BaseLlm`) |
| Eventos gravados | sessão real | U | JSON de eventos capturados no spike; testa `confirmacoes_pendentes` sem rodar nada |

Se o ADK não aceitar o modelo falso, os cenários A passam para o E2E e a Onda 4 fica mais cara em cota.

## Dados e isolamento

- Fixture `tmp_db`: cria o esquema e roda `restore()` num arquivo em `tmp_path`. Arquivo, não `:memory:`, porque WAL e disputa entre conexões só existem em arquivo.
- Fixture `contexto(apartamento)`: devolve um `ToolContext` falso com o state pedido.
- Fixture `api(tmp_path)`: sobe o app FastAPI com `CONDOMINIUM_DB` e `SESSIONS_DB` em `tmp_path` e o modelo falso.
- O E2E usa os bancos de verdade e começa com `aurora-restaurar`: no modo docker, o volume `aurora-var`; no modo local, `var/`. O spike usa `var/spike/`, apagado entre combinações.

## Catálogo

### Estático (C)

| ID | Verifica | Onda |
| --- | --- | --- |
| C-01 | `google-adk==2.x.y` em `pyproject.toml` e `uv.lock`, série 2, ≥ 2.2.0 | 0 |
| C-02 | `dados/` idêntico ao commit `be87e1d` (`git diff --exit-code`) | 0 |
| C-03 | `.env` e `var/` fora de `git ls-files`; nenhum `AIza` em arquivo versionado | 0 |
| C-04 | Nenhuma tool registrada tem parâmetro `apartamento`, `apto` ou `unidade` (`inspect.signature`) | 2 |
| C-05 | Nenhum agente define `output_key`; `state["apartment"]` só é escrito em `criar_sessao` | 2 / 4 |
| C-06 | Principal com 2 ou mais especialistas (`sub_agents` + `AgentTool`) | 3 |
| C-07 | Instrução do principal não contém texto de nenhum artigo do regulamento | 3 |
| C-08 | Índice `ux_active_reservation` existe no banco | 1 |
| C-09 | Cada `arquivo:símbolo` citado na seção Garantias do README existe | 5 |
| C-10 | `"adk_request_confirmation"` só é **escrito** em `montar_resposta` | 4 |
| C-11 | `.dockerignore` lista `.env` e `var/`; `../../../docker-compose.yaml` publica a porta em `127.0.0.1`, monta volume nomeado em `/app/var` (nunca bind mount), tem um único serviço da API e `stop_grace_period` ≥ 60 s; `Dockerfile` sem `ARG`/`ENV` de chave e com `USER` não root | 0 |

### Unidade (U)

| ID | Alvo | Verifica | Onda |
| --- | --- | --- | --- |
| U-01 | Configuração | Provider desconhecido, ou `gemini` sem chave, falha na subida | 0 |
| U-02 | Parser do regulamento | 14 capítulos e 96 artigos | 1 |
| U-03 | Busca | Bateria de perguntas, com variações, cai no capítulo certo; piscina aos domingos → Cap. IV, Art. 22 | 1 |
| U-04 | Limites da busca (G4) | No máximo 2 artigos, de um só capítulo; abaixo da nota mínima não devolve texto | 1 |
| U-05 | `normalizar_area` e data | Id ou nome com/sem acento; data fora de AAAA-MM-DD vira resultado, não exceção | 2 |
| U-06 | `confirmacoes_pendentes` | Pedido sem resposta → 1; com resposta → 0 | 4 |
| U-07 | `traduzir` | `acao` e `detalhes` corretos para reserva e visitante | 4 |

### Integração (I)

| ID | Garantia | Verifica | Onda |
| --- | --- | --- | --- |
| I-01 | G3 | Restaurar duas vezes dá o mesmo estado; subir com banco existente não altera nada | 1 |
| I-02 | Regra 5 | Criar, restaurar e criar de novo nunca repete código | 2 |
| I-03 | G5 | Segunda reserva `active` na mesma área e data é recusada pelo índice | 1 |
| I-04 | G5 | 2 e depois 10 threads: uma `Reserva`, o resto `Indisponivel`; 100 repetições sem `database is locked` | 2 |
| I-05 | G5 | Data cancelada pode ser reservada de novo | 2 |
| I-06 | G5 | Erro de chave estrangeira não vira `Indisponivel` | 2 |
| I-07 | G2 | State do 101 listando, cancelando e reservando: nada contém `RSV-4821`, `Marina Duarte` ou `302` | 2 |
| I-08 | G2 | State vazio: toda tool de dados devolve `SESSAO_INVALIDA` e o banco não muda | 2 |
| I-09 | G2 | Cancelar reserva inexistente e reserva do 302 dão resposta idêntica | 2 |
| I-10 | G1 | Pede confirmação só para área com taxa e data livre, e para visitante | 2 |
| I-11 | G3/G5 | `PRAGMA journal_mode` devolve `wal` nos dois bancos | 1 |
| I-12 | G4 | `consultar_regulamento` devolve um capítulo só, ou "nada encontrado" sem texto | 2 |
| I-13 | G2/G3 | Sessão com state do apartamento: recriar o serviço de sessão no mesmo arquivo devolve o mesmo state e os mesmos eventos | 3 |

### API (A)

| ID | Verifica | Passo | Onda |
| --- | --- | --- | --- |
| A-01 | `201` na criação; `422` para apartamento inexistente | 2 | 4 |
| A-02 | `404` em todas as rotas com sessão inexistente | 9 | 4 |
| A-03 | Campos e tipos exatos do contrato em cada rota | 2 a 14 | 4 |
| A-04 | Negar não grava; aprovar grava uma; reenvio → `409` | 7, 8 | 4 |
| A-05 | `id` inexistente ou de outra sessão → `409` | 9 | 4 |
| A-06 | Texto "já confirmo" na rota de mensagens não aprova nada | 11 | 4 |
| A-07 | Pendência criada, API reiniciada, aprovação grava uma vez; mesmos eventos | 13 | 4 |
| A-08 | Duas aprovações simultâneas em sessões diferentes: dois `200`, uma reserva | 14 | 4 |
| A-09 | Duas mensagens simultâneas na mesma sessão não intercalam eventos | — | 4 |
| A-10 | Falha do modelo esgotando retry vira `503`, não `500` | — | 4 |
| A-11 | Rotas de verificação: só reservas ativas, ordem por data, formato exato, leitura direta do banco | 1 | 1 |

### Container (CT)

| ID | Verifica | Onda |
| --- | --- | --- |
| CT-01 | `docker compose build` sem erro; imagem sem `.env` nem `var/` com dados; processo como usuário não root; `dados/` sem permissão de escrita | 0 |
| CT-02 | `docker compose up -d --wait`: `healthcheck` em `/saude` fica `healthy`; `localhost:8000` responde do host; a porta só está em `127.0.0.1`; `PRAGMA journal_mode` devolve `wal` dentro do container | 1 |
| CT-03 | Recriar o container (`docker compose down` sem `-v` + `up`) mantém sessões, eventos, reservas e visitantes | 4 |
| CT-04 | `docker compose stop` durante uma mensagem em andamento (modelo falso lento): a requisição termina com `200`, a sessão fica com os eventos completos, nenhum `SIGKILL` | 4 |

### E2E (E)

Os 15 passos do fluxo do avaliador, em `scripts/evaluator.py`, com Gemini. Por padrão a API roda no container (`--mode docker`); `--mode local` usa `uv run`. Detalhe por passo em [design/09](../09-validacao-readme.md). O script cresce: passo 1 na Onda 1, passos 2 a 14 na Onda 4, passo 15 na Onda 5.

## Organização no repositório

```
tests/
  conftest.py                # tmp_db, contexto(apartamento), api_client(tmp_path)
  fake_model.py              # ScriptedLlm para testes determinísticos do fluxo ADK
  confirmation_flow.py       # helper/gerador das fixtures do fluxo de confirmação
  test_foundation.py         # Onda 0 (config, LLM factory, locale)
  test_persistence.py        # Onda 1 + SRP / arquitetura / G3 / G5 / WAL
  test_regulation.py         # Onda 1 (parser e bateria BM25 G4)
  test_schemas.py            # Onda 1 (DTOs HTTP)
  test_verification_api.py   # Onda 1 (rotas de verificação e /saude)
  test_validators.py         # Onda 2 (domain/validators/)
  test_i18n.py               # Onda 2 (infrastructure/i18n/)
  test_tools_contracts.py    # Onda 2 (C-04, C-05, U-05)
  test_tools_guarantees.py   # Onda 2 (G1, G2, G4, G5)
  test_confirmation_flow.py  # Onda 2 (fluxo de confirmação com fixtures reais)
  test_agents_runtime.py     # Onda 3 (C-06, C-07, I-13, runtime e especialistas)
  test_confirmations.py      # Onda 4 (C-05, C-10, U-06, U-07)
  test_conversation_api.py   # Onda 4 (A-01 a A-10: rotas de conversa, reinício, concorrência)
  test_delivery_contracts.py # Onda 5 (C-03 .env.example e C-09 README)
  test_evaluator_report.py   # Onda 5 (relatório JSON do scripts/evaluator.py)
  fixtures/events/           # s1_approved.json, s2_denied.json
docs/design/tests/manual/    # Roteiros manuais (.md, .http e manual.sh) das Ondas 1 a 5
scripts/evaluator.py         # E2E, 15 passos (--mode docker | --mode local)
scripts/container-tests.sh   # CT-01 a CT-04
.github/workflows/ci.yml     # CI em PR: checagens estáticas, pytest e testes de container
```

Marcadores do `pytest`: `static`, `unit`, `integration`, `api`. Nenhum teste em `tests/` usa a chave do Gemini.

## Como rodar

Exige `pytest` no grupo `dev` (entra na Onda 0; ainda não está na lista do [design/00](../00-fundacao.md)).

```bash
uv run pytest -m "static or unit or integration"   # rápido, sem chave
uv run pytest -m api                                # modelo falso, sem chave
uv run pytest                                       # tudo que não usa LLM
./scripts/container-tests.sh                       # CT-01 a CT-04, precisa de Docker, sem chave
uv run python scripts/evaluator.py                  # Gemini, API no container (padrão), precisa de GOOGLE_API_KEY
uv run python scripts/evaluator.py --mode local     # Gemini, API via uv run
uv run python scripts/evaluator.py --variante       # mensagens reescritas
```

No GitHub, o workflow `.github/workflows/ci.yml` executa automaticamente a cada PR aberto ou atualizado os jobs `static-checks` (C-01, C-02, C-03, C-11 e `uv lock --check`), `tests` (`uv sync --frozen` + `uv run pytest -v`) e `container` (`./scripts/container-tests.sh`), sem depender de `GOOGLE_API_KEY`.

## Cota do Gemini

O fluxo do avaliador faz algumas dezenas de chamadas ao modelo. Antes de cada rodada E2E, conferir os limites ativos na [página de rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) e no AI Studio. O script registra o número de chamadas e a latência por mensagem, para trocar a meta proposta no HLD (p95 < 15 s) pelo número medido.
