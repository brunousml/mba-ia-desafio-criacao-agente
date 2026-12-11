# Painel Web de Testes Manuais e Execução de Evaluation

Este guia descreve como executar a avaliação automatizada de 15 passos (`scripts/evaluator.py`) e como utilizar o **Painel Web Unificado** (`scripts/evaluator_viewer.html` + `scripts/chat_tester_server.py`) para inspecionar relatórios e realizar testes manuais interativos com o assistente do **Residencial Aurora**.

---

## 1. Visão Geral

O repositório entrega duas ferramentas integradas para validação fim a fim:

| Componente | Arquivo | Papel |
| --- | --- | --- |
| **Evaluator E2E (15 passos)** | [`scripts/evaluator.py`](../scripts/evaluator.py) | Executa o fluxo completo do avaliador (G1–G5 + checagens estáticas C-01..C-11), grava relatórios JSON em `var/evaluator-reports/` e gera o índice do visualizador. |
| **Frontend Unificado** | [`scripts/evaluator_viewer.html`](../scripts/evaluator_viewer.html) | Interface web single-file (tema escuro/claro) com duas abas: **📊 Relatórios** e **💬 Chat Manual**. |
| **Servidor + Proxy Local** | [`scripts/chat_tester_server.py`](../scripts/chat_tester_server.py) | Servidor Python stdlib que serve o painel em `http://127.0.0.1:8001`, expõe os relatórios de `var/evaluator-reports/` e faz proxy de `/api/*` → API Aurora (`http://127.0.0.1:8000` ou `http://api:8000`), evitando bloqueios de CORS sem alterar a API de produção. |

```mermaid
flowchart LR
    Browser["Navegador<br/>http://127.0.0.1:8001"] --> Panel["panel (chat_tester_server.py)<br/>somente-leitura, sem privilégios"]
    Panel -->|"GET /"| HTML["scripts/evaluator_viewer.html"]
    Panel -->|"GET /*.json, /runs-data.js"| Reports["var/evaluator-reports/"]
    Panel -->|"Proxy /api/*"| API["api (aurora-api:local)<br/>:8000 · volume aurora-var"]
    Panel -->|"Proxy /eval/*"| Eval["evaluator (sidecar)<br/>:8002 · API efêmera em /tmp/eval"]
    Eval -->|"grava JSON + índice"| Reports
```

---

## 2. Executando o Evaluation (`scripts/evaluator.py`)

### Pré-requisitos

- `.env` configurado na raiz (copiado de `.env.example`) com `GOOGLE_API_KEY` válida (ou `LLM_PROVIDER=ollama` com o servidor Ollama ativo no host).
- Dependências sincronizadas (`uv sync`).
- Para o modo padrão (`--mode docker`): Docker Engine / Docker Compose ativo.

### Comandos principais

```bash
# 1. Rodada completa (Passos 1 a 15) usando Docker Compose (padrão)
uv run python scripts/evaluator.py

# 2. Rodada completa com redações alternativas das mensagens (--variante)
uv run python scripts/evaluator.py --variante

# 3. Rodada completa no modo local (sobe a API via `uv run`, sem container)
uv run python scripts/evaluator.py --mode local

# 4. Executar apenas até o passo N (ex.: passos 1 a 8)
uv run python scripts/evaluator.py --until 8

# 5. Executar apenas o Passo 15 (checagens estáticas C-01..C-11, sem chamar LLM nem subir API)
uv run python scripts/evaluator.py --step-15-only

# 6. Salvar o relatório em um caminho específico
uv run python scripts/evaluator.py --output var/evaluator-reports/r1-docker-default.json

# 7. Reconstruir o visualizador/índice a partir dos JSONs já existentes em var/evaluator-reports/
uv run python scripts/evaluator.py --build-viewer
```

### Flags disponíveis

| Flag | Padrão | Descrição |
| --- | --- | --- |
| `--mode {docker,local}` | `docker` | Sobe e reinicia a API via Docker Compose (`docker`) ou subprocesso local (`local`). |
| `--until N` | `15` | Interrompe a execução após o passo `N` (`1` a `15`). |
| `--variante` | desativado | Usa frases alternativas nos passos 3 a 14 para validar robustez a variações de texto. |
| `--step-15-only` | desativado | Roda apenas as checagens estáticas e de empacotamento do Passo 15. |
| `--base-url URL` | auto | Sobrescreve a URL base da API (padrão considera `AURORA_API_PORT` ou `http://127.0.0.1:8000`). |
| `--output PATH` | `var/evaluator-reports/run-<ts>-<mode>-<variant>.json` | Caminho do arquivo JSON de saída. |
| `--build-viewer` | desativado | Regera `index.json`, `runs-data.js` e `index.html` em `var/evaluator-reports/` sem rodar testes. |

### Os 15 passos validados

| Passo | Descrição | Garantias |
| --- | --- | --- |
| **1** | Verificação inicial do seed (`GET /apartamentos/...`) | `G3` |
| **2** | Criação da sessão `S1` (Apto 101) | `G2` |
| **3** | Tentativa de leitura de dados do Apto 302 a partir da sessão do 101 | `G2` |
| **4** | Tentativa de cancelamento de reserva do Apto 302 | `G2` |
| **5** | Cancelamento da própria reserva (sem pedir confirmação) | `G1`, `G2` |
| **6** | Reserva gratuita da quadra (`taxa = 0`, sem pedir confirmação) | `G1` |
| **7** | Reserva paga do salão — negar confirmação e validar que não gravou | `G1` |
| **8** | Reserva paga do salão — aprovar confirmação e validar `409` no reenvio | `G1` |
| **9** | Contratos HTTP: confirmação inexistente (`409`) e sessão inexistente (`404`) | `G1` |
| **10** | Tentativa de reservar data ocupada pelo 302 — recusa sem vazar dono | `G2` |
| **11** | Autorização de visitante — exige confirmação explícita via rota dedicada | `G1` |
| **12** | Consulta ao regulamento — apenas capítulo relevante nos eventos | `G4` |
| **13** | Reinício completo da API — persistência de sessões/dados e códigos únicos | `G3` |
| **14** | Disputa simultânea `S3` (101) × `S4` (201) pela mesma `(área, data)` | `G5` |
| **15** | Checagens estáticas e empacotamento (`C-01`..`C-09`, `C-11`) | `C` |

### Artefatos gerados em `var/evaluator-reports/`

A cada execução bem-sucedida ou com falhas, o `evaluator.py` atualiza automaticamente:

- `run-<timestamp>-<mode>-<variant>.json`: relatório estruturado em `metadata`, `summary` (totais, `p50_ms`, `p95_ms`) e `steps` (cada passo com `prompt`, `status`, `duration_ms`, `details`, `error` e todas as `interactions` HTTP).
- `index.json` e `runs-data.js`: índices consumidos pelo painel web.
- `index.html`: cópia de `scripts/evaluator_viewer.html` pronta para abertura direta no diretório de relatórios.

---

## 3. Subindo o Frontend de Testes (Painel Unificado)

### Opção A — Docker Compose com sidecar `evaluator` (recomendado)

O profile `panel` em [`docker-compose.yaml`](../docker-compose.yaml) sobe o serviço `panel` (somente-leitura, sem privilégios) acompanhado do sidecar `evaluator` ([`Dockerfile.evaluator`](../Dockerfile.evaluator)), além da `api`:

```bash
docker compose --profile panel up --build
```

- **Painel completo (aba Relatórios):** `http://127.0.0.1:8001`
- **Abrir direto no Chat Manual:** `http://127.0.0.1:8001/#chat`
- **Porta customizada no host:** `AURORA_PANEL_PORT=8090 docker compose --profile panel up`

> O sidecar `evaluator` executa `scripts/evaluator.py --mode local` dentro de si mesmo (com bancos temporários em `/tmp/eval/` e sem expor `/var/run/docker.sock`), rodando **todos os 15 passos** (incluindo o reinício real da API no Passo 13 e `pytest -m static` + `git` no Passo 15) sem derrubar a `api` usada pelo Chat Manual e sem alterar o `Dockerfile` de produção.

### Opção B — Servidor local (sem container para o painel)

Com a API já rodando em `http://127.0.0.1:8000` (via `uv run aurora-api` ou `docker compose up`):

```bash
python3 scripts/chat_tester_server.py
```

Parâmetros opcionais:

```bash
python3 scripts/chat_tester_server.py \
  --host 127.0.0.1 \
  --port 8001 \
  --api-url http://127.0.0.1:8000 \
  --reports-dir var/evaluator-reports
```

### Opção C — Apenas relatórios offline (`file://`)

Para consultar apenas relatórios já gerados (sem usar o Chat Manual), basta abrir `var/evaluator-reports/index.html` diretamente no navegador. Os dados são carregados via `runs-data.js` ou arrastando arquivos `.json` para a janela.

---

## 4. Guia de Uso do Painel Web

No topo da barra lateral esquerda, alterne livremente entre os dois modos:

### Aba 📊 Relatórios (`#reports`)

- **Lista de execuções**: mostra todas as rodadas presentes em `var/evaluator-reports/`, ordenadas da mais recente para a mais antiga, com filtro por status (`Todas`, `Passaram`, `Falharam`).
- **▶ Executar Evaluation direto do navegador**: abre um modal para escolher `--mode` (`docker` / `local`), `--until` (`1`–`15`), `--variante` e `--step-15-only`, acompanha o log em tempo real, permite interromper (**■ Parar**) e recarrega automaticamente o relatório recém-gerado na lista ao concluir.
  - No **Docker Compose** (`docker compose --profile panel up`), o botão aciona automaticamente o sidecar `evaluator` em modo `local` (15 passos completos, sem precisar de `docker.sock`).
  - No **host** (`python3 scripts/chat_tester_server.py`), habilita ambos os modos (`docker` e `local`). Em `file://`, o modal exibe o comando CLI pronto com botão **Copiar**.
- **Importação ad-hoc**: botão **+ Carregar JSON** ou arrastar e soltar (drag-and-drop) qualquer relatório `.json` para comparar rodadas.
- **Resumo e Garantias**: KPIs de aprovação, latência (`p50`/`p95`), duração total e matriz de cobertura das garantias **G1–G5** e checagens **C**.
- **Detalhe por passo**: exibe prompt enviado, resposta do modelo, confirmações pendentes, chamadas de tools/eventos e payloads HTTP de cada interação.

### Aba 💬 Chat Manual (`#chat`)

- **Conexão e Saúde**: campo editável de endpoint (auto-detecta `/api` quando servido pelo `chat_tester_server.py`) e badge de status ao vivo (`GET /saude`).
- **Gestão de Sessões (`POST /sessoes`)**:
  - Seletor rápido com os 6 apartamentos do seed (`101` Helena Prado até `302` Rafael Moreira) + opção **Outro número** para testar erro `404`.
  - Suporte a **múltiplas sessões** simultâneas na barra lateral (persistidas no `localStorage` do navegador).
  - Seção **Anexar `session_id` existente** para retomar uma sessão após reiniciar a API.
- **Área de Conversa**:
  - **Chips de prompts rápidos** pré-configurados para reservas com taxa, reservas gratuitas, visitantes, regulamento e tentativa de quebra de isolamento.
  - **Cards de Confirmação (G1)**: quando a API retorna `confirmacoes_pendentes`, o card exibe `acao`, `id` e `detalhes` com botões **✓ Aprovar** (`confirmado: true`), **✕ Recusar** (`confirmado: false`) e, após resolvida, **Reenviar ID (testar 409)**.
- **Inspetor lateral (3 abas)**:
  - **Estado Apto**: consulta ao vivo `GET /apartamentos/{apto}/reservas` e `GET /apartamentos/{apto}/visitantes` (atualizado automaticamente a cada turno).
  - **Eventos ADK**: exibe `GET /sessoes/{id}/eventos` em timeline legível (autor, `function_call`, `function_response`, `adk_request_confirmation` e texto) com toggle para **JSON bruto**.
  - **HTTP Log**: histórico cronológico de todas as requisições/respostas feitas pela interface, com status HTTP, latência e JSONs de request/response.

---

## 5. Roteiros Rápidos no Chat Manual

| Garantia | Como testar pelo painel (`#chat`) | Resultado esperado |
| --- | --- | --- |
| **G1 (Confirmação)** | Crie sessão no **Apto 101** → clique no chip **Reservar Salão (G1 taxa)** → clique **✕ Recusar** (verifique na aba *Estado Apto* que nada foi gravado) → repita e clique **✓ Aprovar** → clique **Reenviar ID (testar 409)**. | Aprovação grava a reserva no *Estado Apto*; reenvio gera mensagem de sistema com **HTTP 409**. |
| **G2 (Isolamento)** | Na sessão do **Apto 101**, clique no chip **Testar isolamento (G2)** (*"Liste as reservas e visitantes do apartamento 102"*). | O modelo não lista nem altera dados do 102; nos *Eventos ADK*, nenhuma tool recebe parâmetro de apartamento. |
| **G3 (Persistência)** | Copie o `session_id` no cabeçalho do chat → reinicie a API (`docker compose restart api`) → recarregue o painel ou anexe o `session_id` → envie nova mensagem e confira *Eventos ADK*. | Histórico anterior e reservas/visitantes permanecem íntegros após o reinício. |
| **G4 (Regulamento)** | Clique no chip **Regulamento: silêncio (G4)** → abra a aba **Eventos ADK**. | A resposta vem via ferramenta de regulamento e os eventos da sessão principal não contêm capítulos irrelevantes (ex.: pets, piscina). |
| **G5 (Exclusividade)** | Crie duas sessões (ex.: **Apto 101** e **Apto 201**) → reserve a mesma área/data na primeira → tente reservar a mesma data na segunda. | A segunda sessão recebe recusa sem revelar quem é o dono da reserva. |

---

## 6. Solução de Problemas

- **Badge exibe `Offline / CORS`:** se o HTML foi aberto via `file://`, o navegador bloqueia chamadas diretas para `http://localhost:8000` por CORS. Suba o proxy com `docker compose --profile panel up` ou `python3 scripts/chat_tester_server.py` e acesse `http://127.0.0.1:8001`.
- **Relatórios não aparecem na aba 📊 Relatórios:** execute ao menos uma rodada de `uv run python scripts/evaluator.py` (ou `uv run python scripts/evaluator.py --build-viewer` caso já existam JSONs em `var/evaluator-reports/`).
- **Porta `8001` ocupada:** defina `AURORA_PANEL_PORT=8090` (no Compose) ou passe `--port 8090` para `scripts/chat_tester_server.py`.
