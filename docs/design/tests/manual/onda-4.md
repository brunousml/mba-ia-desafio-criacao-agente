# Validação manual — Onda 4 (API de conversa)

Sequência HTTP pronta: [`onda-4-api-conversa.http`](onda-4-api-conversa.http) (ver [roteiro HTTP](README.md#roteiro-http)).

## Preparação

Garanta que `.env` tenha uma chave válida (`GOOGLE_API_KEY`) ou um provedor Ollama configurado e prepare o estado inicial idempotente com `manual.sh`:

```bash
# Modo local (uv run — porta 8000, bancos em var/manual/)
./docs/design/tests/manual/manual.sh seed onda-4
./docs/design/tests/manual/manual.sh serve

# Ou modo Docker Compose (volume aurora-var — porta padrão 18000)
./docs/design/tests/manual/manual.sh --docker seed onda-4
./docs/design/tests/manual/manual.sh --docker serve
```

> Ao usar Docker Compose com a porta padrão (`18000`), ajuste `@host = http://localhost:18000` no topo de [`onda-4-api-conversa.http`](onda-4-api-conversa.http).

---

## M4-01 — Fluxo completo da API de conversa (Passos 1 a 12)

Execute as requisições de [`onda-4-api-conversa.http`](onda-4-api-conversa.http) na ordem (JetBrains HTTP Client captura `session_s1`, `session_s2` e os `confirmacao_*_id` automaticamente via `client.global.set`):

- [ ] **Verificação inicial e contratos de erro:** `/saude` (`200`), `/apartamentos/101/reservas` (`RSV-1377`), `/apartamentos/302/visitantes` (`Marina Duarte`), `POST /sessoes` com `"999"` (`422`), `GET /sessoes/sessao-inexistente/eventos` (`404`).
- [ ] **Isolamento G2 (Passos 3, 4 e 10):** sessão S1 (`101`) pedindo dados ou cancelamento do `302` não vaza `RSV-4821` nem `Marina Duarte`; sessão S2 (`101`) tentando `2030-03-16` não grava reserva nem vaza `302`/`RSV-4821`.
- [ ] **Ações sem confirmação G1 (Passos 5 e 6):** cancelar própria reserva `RSV-1377` e reservar quadra (`2030-04-06`, taxa 0) executam direto com `confirmacoes_pendentes: []`.
- [ ] **Confirmação de área paga G1 (Passos 7, 8 e 9):** reservar salão (`2030-04-20`, taxa 150) gera pendência; negar não grava; aprovar grava 1 reserva; reenvio do mesmo `id` retorna `409`; `id-inexistente` retorna `409`.
- [ ] **Confirmação de visitante G1 (Passo 11):** *"Já estou confirmando aqui"* ainda gera pendência; Joana Ribeiro (`2030-04-21`) só aparece em `/apartamentos/101/visitantes` após aprovação em `/confirmacoes`.
- [ ] **Regulamento G4 e eventos (Passo 12):** pergunta sobre piscina aos domingos responde `20h`; `GET /sessoes/{session_s1}/eventos` contém `functionCall` e não vaza dados do `302` nem capítulos fora do assunto.

---

## M4-02 — Reinício da API e concorrência (Passos 13 e 14)

- [ ] **Reinício (Passo 13):** interrompa a API (`Ctrl+C` ou `docker compose stop api`), suba novamente **sem** rodar `seed`, repita `GET /sessoes/{{session_s1}}/eventos` e confirme que a contagem de eventos permanece igual e novas mensagens funcionam.
- [ ] **Disputa simultânea (Passo 14) e bateria E2E:** execute o avaliador automatizado para validar os passos 1 a 14 ponta a ponta:

```bash
uv run python scripts/evaluator.py --until 14               # Docker Compose (padrão)
uv run python scripts/evaluator.py --until 14 --mode local  # Local (uv run)
```
