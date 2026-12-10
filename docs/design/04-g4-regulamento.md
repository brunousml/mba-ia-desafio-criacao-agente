# 04 — Garantia 4: o regulamento é consultado, não carregado

> **Status:** Onda 1 — ✅ concluída · Onda 2 — ✅ concluída (tool; agente `regulamento` + `AgentTool` na Onda 3).

| | |
| --- | --- |
| Requisito | Req. 5 (Garantia 4) |
| Onda | 1 (índice e busca, Python puro) e 2 (tool e agente) |
| Depende de | [00 Fundação](00-fundacao.md); topologia do [01 Spike](01-spike-confirmacao.md) só para o agente |
| Habilita | agente `regulamento` em [07](07-r1-agentes.md) |
| Passos do avaliador | 12 (piscina aos domingos, sem vazamento), 15 (principal sem regulamento) |

Fora do caminho crítico: o índice e a busca não dependem do ADK e podem ser feitos em paralelo à Onda 0.

## Requisitos (EARS)

- **G4-01** QUANDO o morador perguntar algo sobre o regulamento, o sistema DEVE responder com base nos artigos devolvidos pela tool de consulta.
- **G4-02** A tool DEVE devolver no máximo 2 artigos, todos do mesmo capítulo.
- **G4-03** SE nenhum capítulo atingir a pontuação mínima, ENTÃO a tool DEVE devolver "nada encontrado", sem texto do regulamento.
- **G4-04** O agente principal NÃO DEVE receber o regulamento, nem trechos dele, nas instruções.
- **G4-05** Nenhum evento da sessão DEVE conter texto de capítulo diferente do capítulo da pergunta.

## Design

### O documento

`dados/regulamento.md`: 14 capítulos (`## Capítulo N: Título`) e 96 artigos (`**Art. N.**`), com incisos e parágrafo único dentro do artigo. A piscina é o Capítulo IV; o Art. 22, inciso II, diz "Aos domingos e feriados, a piscina funciona das 9h às 20h". Há frases-isca em outros capítulos (coleira refletiva cor de mostarda, Art. 54, Cap. VIII; plástico bolha lilás, Art. 65, Cap. IX).

### Índice (`src/aurora/domain/entities/` + `src/aurora/infrastructure/regulation/markdown_parser.py`)

Lido uma vez na subida, em memória (`article.py`, `chapter.py`, `regulation_index.py`):

```python
@dataclass(frozen=True)
class Article:
    number: int
    text: str            # do "**Art. N.**" até o próximo artigo ou capítulo

@dataclass(frozen=True)
class Chapter:
    number: str          # "IV"
    title: str           # "Piscina"
    articles: tuple[Article, ...]
```

### Busca (`src/aurora/infrastructure/regulation/bm25_search.py` + `src/aurora/application/use_cases/regulation/search_regulation.py`), em duas etapas

1. **Escolher o capítulo.** Normaliza pergunta e textos (minúsculas, sem acento, sem stopwords em pt-BR) e pontua cada capítulo: termos da pergunta no título valem mais; depois, termos no corpo, com peso pela raridade do termo entre capítulos (um BM25 simplificado). Fica o capítulo com maior nota, se passar do mínimo.
2. **Escolher os artigos dentro dele.** Mesma pontuação por artigo, só dentro do capítulo escolhido. Devolve o 1º e, se a nota dele for próxima, o 2º.

Por que sem embeddings: 96 artigos com títulos de capítulo claros; ranking por palavras resolve, roda sem serviço externo e é previsível no teste. Por que capítulo primeiro: garante G4-02 por construção, em vez de torcer para os 2 melhores artigos caírem no mesmo capítulo.

Uma lista pequena de sinônimos ajuda a variação de redação (`domingo` ↔ `domingos/feriados`, `cachorro` ↔ `cães/animais`, `festa` ↔ `salão`).

### Tool (`src/aurora/infrastructure/adk/tools/regulation.py`)

```python
def search_regulation(query: str) -> dict[str, Any]:
    """Search the condominium internal regulation for articles answering the question."""
    # {"found": True, "chapter": "IV — Piscina", "articles": [{"number": 22, "text": "..."}]}
    # ou {"found": False}
```

### Agente e isolamento

- Agente `regulamento` com só essa tool. Instrução: responder apenas com base nos artigos devolvidos, citar o número do artigo, dizer que não encontrou quando for o caso.
- Acionado pelo principal como `AgentTool` (decisão de 08/12, confirmada no spike S-7): os eventos internos do `AgentTool` (incluindo chamadas e resultados de `consultar_regulamento`) não entram na sessão do morador — apenas a chamada e a resposta final do `AgentTool`.
- Duas camadas de defesa: mesmo que o resultado da tool entre na sessão (plano B do spike), ele só traz artigos de um capítulo.
- O principal não tem nada do regulamento nas instruções; ele só sabe que existe um especialista para dúvidas de regras.

## Tarefas

| ID | Onda | Tarefa |
| --- | --- | --- |
| T-G4-01 | 1 | Parser do regulamento em capítulos e artigos; conferir 14 capítulos e 96 artigos |
| T-G4-02 | 1 | Busca em duas etapas + sinônimos |
| T-G4-03 | 1 | Bateria de perguntas (com variações de redação) → capítulo esperado; inclui "Até que horas a piscina funciona aos domingos?" → Cap. IV, Art. 22 |
| T-G4-04 | 2 | Tool `search_regulation` (`build_regulation_tools`) |
| T-G4-05 | 3 | Agente `regulamento` + `AgentTool` |
| T-G4-06 | 5 | Checagem no script: nenhum evento contém texto de artigo de outro capítulo; instruções do principal não contêm texto do regulamento |

## Critério de pronto

- T-G4-03 passa para todas as perguntas da bateria.
- Passo 12: resposta traz 20h; nenhum evento de S1 contém texto de capítulo diferente do IV (checado artigo a artigo, não só pelas iscas).
