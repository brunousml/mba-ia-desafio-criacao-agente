# Testes da Onda 0 — Fundação e risco

| | |
| --- | --- |
| Design docs | [00 Fundação](../00-fundacao.md), [01 Spike da confirmação](../01-spike-confirmacao.md) |
| Execução | [Plano da rodada de spike](../spike/README.md) (blocos B0 a B6) |
| Camadas | Estático (C), Unidade (U), Fumaça (SM), Spike (S), Container (CT-01) |
| Dublês | Modelo falso (testado aqui pela primeira vez) |
| Precisa de chave? | Sim: SM-01 e o fechamento do spike usam Gemini |
| Portão | S-1 a S-5, S-7 e S-8 passam com Gemini e SQLite, também depois de reiniciar. Versão do ADK e topologia fixadas |
| Estratégia | [testes.md](testes.md) |

## Estratégia nesta onda

Esta onda ainda não testa o produto: ela **decide sob quais condições o produto pode existir**. A maior parte do esforço vai para o spike, que é experimento e não teste de regressão. O código dele é descartável.

Três decisões de estratégia saem daqui e valem para as ondas seguintes:

1. **O modelo falso funciona ou não.** Se o ADK aceitar um `BaseLlm` roteirizado, a camada API (Onda 4) roda sem cota. Se não aceitar, ela vira E2E.
2. **Eventos reais gravados.** Os eventos de S-1 e S-2 são salvos como fixture e alimentam U-06 e U-07 na Onda 4, sem precisar rodar o ADK de novo.
3. **Combinação vencedora.** Versão, bloqueios de transferência e retomada do `App` passam a ser a configuração testada em todas as outras ondas.

A ordem é: ler o código do ADK, varrer as combinações com o modelo falso (determinístico, sem cota) e fechar com Gemini. Só o resultado com Gemini decide o go/no-go.

## Pré-condições

- `uv` e Ollama instalados (feito em 08/12).
- `GOOGLE_API_KEY` no `.env` (falta).
- Bancos do spike em `var/spike/`, apagados entre combinações.

## Testes

### Estático e unidade (permanentes)

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| C-01 | `google-adk==2.x.y` fixado em `pyproject.toml` e `uv.lock` | Versão exata, série 2, ≥ 2.2.0 |
| C-02 | `dados/` intacto | `git diff --exit-code be87e1d -- dados/` sai com 0 |
| C-03 | Nada sensível versionado | `git ls-files` sem `.env` e sem `var/`; nenhum `AIza` nos arquivos versionados |
| U-01 | Configuração | `LLM_PROVIDER=xyz` e `gemini` sem chave falham com mensagem clara antes de aceitar requisições |
| C-11 | Empacotamento | `.dockerignore` com `.env` e `var/`; `../../../docker-compose.yaml` com porta em `127.0.0.1`, volume nomeado em `/app/var`, um serviço da API, `stop_grace_period` ≥ 60 s; `Dockerfile` sem chave e com `USER` não root |

Estes cinco entram em `tests/` e passam a rodar em todas as ondas.

### Container

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| CT-01 | Imagem de execução | `docker compose build` sem erro; `docker run --rm aurora-api:local ls -a /app` sem `.env` nem `var/` com dados; `id -u` diferente de 0; escrita em `/app/dados` falha |

### Fumaça

| ID | Verifica | Critério de passagem |
| --- | --- | --- |
| SM-01 | Agente com uma tool de soma, com Gemini | A tool é chamada e o resultado aparece na resposta; ID do modelo e limites do free tier anotados |
| SM-02 | Mesmo agente com Ollama (`qwen3.8:27b-mlx`) | Resultado registrado; não bloqueia |
| SM-03 | Modelo falso dentro de um `Runner` | Devolve a chamada roteirizada e o `Runner` executa a tool. Decide se a camada API existe |

### Spike

Matriz completa e variáveis a combinar em [design/01](../01-spike-confirmacao.md). Cada cenário roda primeiro com o modelo falso; a combinação vencedora roda **3 vezes** com Gemini em S-1, S-2 e S-3.

| # | Cenário | Exigido no go | Evidência a guardar |
| --- | --- | --- | --- |
| S-1 | Pedir, aprovar → executa 1 vez | sim | Eventos completos (vira fixture) |
| S-2 | Pedir, negar → nada gravado | sim | Eventos completos e texto devolvido ao modelo |
| S-3 | Pedir, reiniciar a API, aprovar → executa 1 vez | sim | Contagem de linhas antes e depois |
| S-4 | Reenviar a mesma resposta → nada executa | sim | Resposta da camada própria |
| S-5 | Mensagem nova depois da confirmação → responde | sim | Eventos |
| S-6 | Após transferência, o principal volta a responder | **recomendado** | Autor de cada evento |
| S-7 | `AgentTool` não expõe eventos internos na sessão do pai | sim | Lista de eventos do pai |
| S-8 | Duas sessões aprovando ao mesmo tempo, sem `database is locked` | sim | Log e status das duas |
| S-9 | S-1 e S-2 com Ollama | não | Resultado |
| S-10 | Mensagem nova com pendência aberta, depois aprovar | não, só registrar | Se a pendência continua válida |
| S-11 | Modelo falha na retomada, antes da tool | não, só registrar | Se a resposta já foi gravada |
| S-12 | Duas confirmações simultâneas na mesma sessão | não, só registrar | Quantas execuções sem a nossa trava |

Perguntas que o spike responde por leitura ou instrumentação (lista completa no [plano do spike](../spike/README.md)): `connect_args` no `DatabaseSessionService`, `tool_context` fora da declaração enviada ao modelo, state após reinício, thread da tool síncrona, aliases do `model_dump`, retry do `google-genai`, spans OTel, latência por mensagem.

## Critério de interrupção

Se em 5 h nenhuma combinação passar S-1 e S-3, parar de variar a versão e decidir entre o plano B (tudo por transferência) e o plano C (confirmação própria em duas fases). Se o plano B for escolhido, a I-12 da Onda 2 passa a ser a única defesa da G4 e precisa de mais casos.

## Como rodar

```bash
uv sync
uv run pytest -m "static or unit"   # C-01 a C-03, C-11, U-01
docker compose build                   # CT-01 (ver scripts/container-tests.sh)
uv run python spike/matrix.py          # varre a matriz com o modelo falso
uv run python spike/matrix.py --gemini --repetitions 3 --scenarios S-1,S-2,S-3
```

No GitHub Actions, o workflow principal `.github/workflows/ci.yml` orquestra em todo `pull_request` um workflow dedicado por camada: `hygiene.yml` (C-01, C-02, C-03, C-11 e `uv lock --check`), `quality.yml` (`ruff`, `mypy`, `import-linter` e cobertura de markers), `security.yml` (`gitleaks`, `pip-audit`, `trivy` em `fs`/`config`), `tests.yml` separado nas 4 camadas (`static`, `unit`, `integration`, `api`) e `container.yml` (CT-01 + scan `trivy` da imagem).

## Saídas

- `docs/design/spike/resultados.md`: uma linha por cenário e combinação (versão, bloqueios, retomada, modelo, passou/falhou, trecho do evento ou erro).
- `tests/fixtures/events/s1_approved.json` e `s2_denied.json`: eventos reais para a Onda 4.
- Tabela de saída do [design/01](../01-spike-confirmacao.md) preenchida.
- Decisão registrada: a camada API usa modelo falso ou vira E2E.

## Fica para depois

- Testes das tools reais: Onda 2. O spike usa uma tool `gravar` de teste.
- Testes do contrato da API: Onda 4. O spike tem só três rotas mínimas.
