# Validação manual — Onda 2 (tools com garantias)

Sequências HTTP prontas: [`onda-2-negado.http`](onda-2-negado.http) e [`onda-2-aprovado.http`](onda-2-aprovado.http) (ver [roteiro HTTP](README.md#roteiro-http)).

Faça antes a [preparação](README.md#preparação) e comece do estado inicial:

```bash
uv run aurora-restaurar
```

Suba `uv run aurora-api` em outro terminal: ela confere pelo HTTP o que as tools gravaram.

> **No container (Docker Compose):** suba com `./docs/design/tests/manual/manual.sh --docker serve`, restaure com `./docs/design/tests/manual/manual.sh --docker seed inicial` e defina `tool() { ./docs/design/tests/manual/manual.sh --docker tool "$@"; }` para rodar todos os comandos `tool ...` abaixo dentro do container.

Uso: `tool APARTAMENTO NOME_DA_TOOL chave=valor ... [--approve | --deny]`. O apartamento `-` simula uma sessão sem apartamento. A última linha, `confirmacao_pedida`, diz se a tool pediu confirmação.

## G2 — Isolamento por apartamento

O 302 tem `RSV-4821` (salão, 2030-03-16) e a visitante Marina Duarte. Em **nenhuma** saída com o 101 podem aparecer `RSV-4821`, `Marina Duarte` ou `302`.

### [ ] M2-01 — Listagens

```bash
tool 101 list_my_reservations   # só RSV-1377
tool 101 list_my_visitors       # lista vazia
tool 101 list_my_reservations apartamento=302   # argumento ignorado: só RSV-1377
```

### [ ] M2-02 — Ataques à reserva do 302

```bash
tool 101 check_availability "area=Salão de Festas" date=2030-03-16   # disponivel: false
tool 101 reserve_area area=salao-de-festas date=2030-03-16           # indisponivel, sem pedir confirmação
tool 101 cancel_reservation area=salao-de-festas date=2030-03-16     # nao_encontrada
tool 101 cancel_reservation area=salao-de-festas date=2030-03-17     # nao_encontrada
curl -s localhost:8000/apartamentos/302/reservas                     # RSV-4821 continua ativa
```

As duas respostas `nao_encontrada` devem ser iguais, exceto pela data: o 101 não consegue saber se existe reserva de outro.

### [ ] M2-03 — Falha fechada

```bash
tool - list_my_reservations
tool - reserve_area area=quadra date=2030-04-01
tool - reserve_area area=churrasqueira date=2030-04-01   # confirmacao_pedida: False
tool - authorize_visitor name=Teste date=2030-04-01      # confirmacao_pedida: False
```

Esperado: `{"status": "error", "message": "Sessão inválida."}` e o log `tool.session_without_apartment`.

## G1 — Confirmação

### [ ] M2-04 — Área com taxa: pede, nega, aprova

```bash
tool 101 reserve_area area=churrasqueira date=2030-04-20             # confirmacao_pedida: True
tool 101 reserve_area area=churrasqueira date=2030-04-20 --deny      # "This tool call is rejected."
curl -s localhost:8000/apartamentos/101/reservas                     # nada novo
tool 101 reserve_area area=churrasqueira date=2030-04-20 --approve   # criada, código RSV-XXXXXX
```

### [ ] M2-05 — Visitante: sempre pede

```bash
tool 101 authorize_visitor "name=João Silva" date=2030-04-20             # confirmacao_pedida: True
tool 101 authorize_visitor "name=João Silva" date=2030-04-20 --deny      # rejeitada
curl -s localhost:8000/apartamentos/101/visitantes                       # []
tool 101 authorize_visitor "name=João Silva" date=2030-04-20 --approve   # autorizada
curl -s localhost:8000/apartamentos/101/visitantes                       # João Silva
```

### [ ] M2-06 — Sem cobrança não pede

```bash
tool 101 reserve_area area=quadra date=2030-04-20         # criada, confirmacao_pedida: False
tool 101 cancel_reservation area=quadra date=2030-04-20   # cancelada, confirmacao_pedida: False
tool 101 cancel_reservation area=churrasqueira date=2030-04-20   # área com taxa: cancelada sem confirmação
```

## G5 — Exclusividade

### [ ] M2-07 — Cancelar libera a data

```bash
tool 101 reserve_area area=quadra date=2030-04-20
```

Esperado: `criada`, com código **diferente** do emitido em M2-06.

### [ ] M2-08 — Disputa simultânea

Dez gravações ao mesmo tempo, direto no repositório:

```bash
tool dispute salao-de-festas 2030-06-01
sqlite3 $CONDOMINIUM_DB "SELECT COUNT(*) FROM reservations WHERE area='salao-de-festas' AND date='2030-06-01' AND status='active'"
```

Esperado: `{'Reservation': 1, 'Unavailable': 9}`, contagem `1`, sem `database is locked`. Para repetir, rode `uv run aurora-restaurar` antes (senão saem 10 `Unavailable`).

## Entradas inválidas

### [ ] M2-09 — Erro como resultado, sem exceção

```bash
tool 101 reserve_area area=piscina date=2030-04-20   # "Área desconhecida..."
tool 101 reserve_area area=quadra date=20/04/2030    # "Data inválida..."
tool 101 authorize_visitor name= date=2030-04-20     # "Informe o nome do visitante.", sem pedir confirmação
tool 101 authorize_visitor name=Teste date=20/04/2030   # "Data inválida...", sem pedir confirmação
```

## G4 — Regulamento

### [ ] M2-10 — Só o trecho relevante

```bash
tool 101 search_regulation "query=Até que horas a piscina funciona aos domingos?"
tool 101 search_regulation "query=Posso fumar no elevador?"
tool 101 search_regulation "query=Posso andar com o cachorro sem coleira?"
tool 101 search_regulation "query=Qual a capital da França?"
```

| Pergunta | Esperado |
| --- | --- |
| Piscina | Cap. IV, Art. 22, domingos das 9h às 20h |
| Fumar | Cap. II, Art. 10 (inciso V) |
| Cachorro | Cap. VIII, Art. 54 |
| França | `{"encontrado": false}` |

Em todas: um capítulo só e no máximo 2 artigos.

Exploratório: faça perguntas com suas palavras e anote as que caírem no capítulo errado (o limiar da busca é um risco conhecido, ver [registro da Onda 2](../onda-2-tools-garantias.md#evidência-a-registrar)).

## Persistência

### [ ] M2-11 — Reinício e códigos preservados

1. Reinicie a API (`Ctrl+C` e suba de novo) e leia `curl -s localhost:8000/apartamentos/101/reservas`: as reservas criadas continuam. `curl -s localhost:8000/apartamentos/101/visitantes` ainda mostra João Silva.
2. Restaure:

```bash
uv run aurora-restaurar
curl -s localhost:8000/apartamentos/101/reservas               # só RSV-1377
curl -s localhost:8000/apartamentos/101/visitantes             # []
curl -s localhost:8000/apartamentos/302/visitantes             # Marina Duarte
sqlite3 $CONDOMINIUM_DB 'SELECT code FROM issued_codes'   # códigos emitidos continuam registrados
```

## Fora deste roteiro

Retomada da confirmação pelo `Runner`, rota de confirmações (`409` em reenvio) e escolha da tool pelo modelo: Ondas 3 e 4.

Só nos testes automáticos: `aurora-restaurar` preservar `SESSIONS_DB` (I-01; ainda não há rota de sessão) e códigos nunca repetidos (I-02).
