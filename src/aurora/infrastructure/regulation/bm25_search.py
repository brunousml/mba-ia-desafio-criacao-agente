"""Two-stage deterministic BM25 search over the condominium regulation (Guarantee 4).

Stage 1 selects at most one chapter; Stage 2 selects at most two articles strictly
within that chapter. If no chapter clears the minimum relevance threshold, returns None.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from aurora.domain.entities import (
    Article,
    Chapter,
    RegulationIndex,
    RegulationSearchResult,
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "ao",
        "aos",
        "as",
        "ate",
        "com",
        "como",
        "da",
        "das",
        "de",
        "deve",
        "devem",
        "do",
        "dos",
        "e",
        "em",
        "entre",
        "essa",
        "esse",
        "esta",
        "este",
        "foi",
        "ha",
        "isso",
        "isto",
        "ja",
        "mais",
        "mas",
        "meu",
        "minha",
        "na",
        "nao",
        "nas",
        "nem",
        "no",
        "nos",
        "num",
        "numa",
        "o",
        "onde",
        "os",
        "ou",
        "para",
        "pela",
        "pelas",
        "pelo",
        "pelos",
        "permitida",
        "permitido",
        "pode",
        "podem",
        "por",
        "posso",
        "proibida",
        "proibido",
        "quais",
        "qual",
        "quando",
        "que",
        "sao",
        "se",
        "sem",
        "ser",
        "seu",
        "seus",
        "so",
        "sobre",
        "sua",
        "suas",
        "tambem",
        "tem",
        "ter",
        "toda",
        "todas",
        "todo",
        "todos",
        "um",
        "uma",
        "umas",
        "uns",
        "usar",
        "uso",
    }
)

# Domain synonyms (normalized: lowercase, ASCII without accents).
_SYNONYMS: dict[str, tuple[str, ...]] = {
    "academia": ("ginastica", "exercicios", "musculacao", "aparelho", "personal"),
    "animal": ("animais", "cao", "caes", "pet", "estimacao", "cachorro", "gato"),
    "animais": ("animal", "cao", "caes", "pet", "estimacao", "cachorro", "gato"),
    "barulho": ("ruido", "ruidos", "silencio", "som", "sossego"),
    "bicicleta": ("bicicletas", "bicicletario", "garagem", "veiculo"),
    "cachorro": ("cao", "caes", "animal", "animais", "pet", "estimacao"),
    "carro": ("veiculo", "veiculos", "garagem", "vaga", "estacionamento"),
    "churrasco": ("churrasqueira",),
    "churrasqueira": ("churrasco",),
    "coleira": ("guia", "cao", "caes", "animal", "animais"),
    "comercial": ("comerciais", "residencial", "atividades"),
    "comerciais": ("comercial", "residencial", "atividades"),
    "crianca": ("criancas", "menores", "brinquedoteca", "playground"),
    "criancas": ("crianca", "menores", "brinquedoteca", "playground"),
    "delivery": ("entrega", "entregas", "encomenda", "portaria"),
    "domingo": ("domingos", "feriados", "feriado"),
    "domingos": ("domingo", "feriados", "feriado"),
    "encomenda": ("encomendas", "entrega", "entregas", "portaria", "correspondencia"),
    "entrega": ("entregas", "encomenda", "encomendas", "portaria"),
    "festa": ("festas", "salao"),
    "festas": ("festa", "salao"),
    "fumar": ("cigarro",),
    "garagem": ("veiculo", "veiculos", "vaga", "vagas", "estacionamento"),
    "gato": ("animal", "animais", "pet", "estimacao"),
    "horario": ("horas", "hora", "periodo", "periodos", "funciona", "funcionamento"),
    "horas": ("horario", "periodo", "periodos", "funciona"),
    "infracao": ("infracoes", "penalidade", "penalidades", "multa", "advertencia"),
    "lixo": ("coleta", "reciclagem", "reciclavel", "descarte", "residuo", "residuos"),
    "moto": ("motocicleta", "veiculo", "veiculos", "garagem", "vaga"),
    "mudanca": ("mudancas", "moveis", "icamento"),
    "mudancas": ("mudanca", "moveis", "icamento"),
    "multa": ("multas", "penalidade", "penalidades", "infracao", "infracoes", "advertencia"),
    "obra": ("obras", "reforma", "reformas", "entulho"),
    "obras": ("obra", "reforma", "reformas", "entulho"),
    "penalidade": ("penalidades", "infracao", "infracoes", "multa", "advertencia"),
    "pet": ("animal", "animais", "cao", "caes", "estimacao"),
    "piscina": ("deck", "agua", "natacao", "ducha"),
    "portaria": ("seguranca", "visitante", "visitantes", "acesso", "identificacao"),
    "quadra": ("poliesportiva", "esporte", "esportes"),
    "reciclagem": ("lixo", "coleta", "reciclavel", "descarte"),
    "reforma": ("reformas", "obra", "obras", "entulho"),
    "reformas": ("reforma", "obra", "obras", "entulho"),
    "ruido": ("ruidos", "barulho", "silencio", "som", "sossego"),
    "silencio": ("ruido", "ruidos", "barulho", "som", "sossego", "convivencia"),
    "sindico": ("administracao", "subsindico", "conselho", "assembleia"),
    "veiculo": ("veiculos", "carro", "garagem", "vaga", "estacionamento"),
    "visitante": ("visitantes", "portaria", "acesso", "seguranca"),
    "visitantes": ("visitante", "portaria", "acesso", "seguranca"),
}

# Words that only say where something happens. Alongside other terms they must not
# outweigh the subject ("fumar no elevador" is about smoking, not about moving out).
_PLACE_TERMS: frozenset[str] = frozenset(
    {"corredor", "corredores", "elevador", "elevadores", "escada", "escadas", "hall", "halls"}
)
_PLACE_WEIGHT = 0.2
# With only these around them, "elevador de serviço" is itself the subject.
_SERVICE_ELEVATOR_TERMS: frozenset[str] = _PLACE_TERMS | {"agendar", "reservar", "servico"}

_BM25_K1 = 1.2
_BM25_B = 0.75
_TITLE_WEIGHT = 4.0
_SYNONYM_WEIGHT = 0.6
_MIN_CHAPTER_SCORE = 2.55
_SECOND_ARTICLE_RATIO = 0.65


def normalize_text(text: str) -> str:
    """Lowercase and strip diacritics for accent-insensitive Portuguese matching."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def tokenize(text: str) -> list[str]:
    """Extract normalized non-stopword tokens from text."""
    normalized = normalize_text(text)
    tokens: list[str] = []
    for token in _TOKEN_RE.findall(normalized):
        if len(token) < 2 or token in _STOPWORDS:
            continue
        tokens.append(token)
    return tokens


def _expand_query(tokens: list[str]) -> dict[str, float]:
    """Assign weights to original query tokens (1.0) and expanded synonyms (0.6)."""
    weights: dict[str, float] = {}
    for token in tokens:
        weights[token] = max(weights.get(token, 0.0), 1.0)
        singular: str | None = None
        if token.endswith("s") and len(token) > 3:
            candidate = token[:-1]
            if candidate not in _STOPWORDS:
                singular = candidate
                weights[singular] = max(weights.get(singular, 0.0), 0.85)
        for syn in _SYNONYMS.get(token, ()):
            weights[syn] = max(weights.get(syn, 0.0), _SYNONYM_WEIGHT)
        if singular is not None:
            for syn in _SYNONYMS.get(singular, ()):
                weights[syn] = max(weights.get(syn, 0.0), _SYNONYM_WEIGHT)
    # Furniture in the elevator is a move; furniture elsewhere is not.
    if "moveis" in tokens and {"elevador", "elevadores"} & set(tokens):
        for term in ("mudanca", "mudancas"):
            weights[term] = max(weights.get(term, 0.0), _SYNONYM_WEIGHT)
    service_elevator = "servico" in tokens and set(tokens) <= _SERVICE_ELEVATOR_TERMS
    if not service_elevator and any(token not in _PLACE_TERMS for token in tokens):
        for term in _PLACE_TERMS & weights.keys():
            weights[term] = _PLACE_WEIGHT
    return weights


def _compute_idf(doc_tokens_list: list[set[str]]) -> dict[str, float]:
    """Compute smoothed BM25 inverse document frequency across a collection."""
    num_docs = len(doc_tokens_list)
    df: Counter[str] = Counter()
    for doc_tokens in doc_tokens_list:
        df.update(doc_tokens)
    return {
        term: math.log(1.0 + (num_docs - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()
    }


def _bm25_score(
    query_weights: dict[str, float],
    doc_counts: Counter[str],
    doc_len: int,
    avg_doc_len: float,
    idf: dict[str, float],
) -> float:
    """Compute weighted BM25 score for a single document."""
    if doc_len == 0 or avg_doc_len <= 0:
        return 0.0
    score = 0.0
    for term, q_weight in query_weights.items():
        tf = doc_counts.get(term, 0)
        if tf == 0:
            continue
        term_idf = idf.get(term, 0.0)
        denom = tf + _BM25_K1 * (1.0 - _BM25_B + _BM25_B * (doc_len / avg_doc_len))
        score += q_weight * term_idf * (tf * (_BM25_K1 + 1.0)) / denom
    return score


class Bm25RegulationRepository:
    """RegulationRepository implementation using precomputed two-stage BM25 scoring."""

    def __init__(self, index: RegulationIndex) -> None:
        self._index = index

        self._chapter_title_tokens: list[Counter[str]] = []
        self._chapter_body_tokens: list[Counter[str]] = []
        chapter_doc_sets: list[set[str]] = []

        self._article_tokens_by_key: dict[tuple[str, int], tuple[Counter[str], int]] = {}
        article_doc_sets: list[set[str]] = []
        article_lengths: list[int] = []

        for chapter in index.chapters:
            t_counter = Counter(tokenize(chapter.title))
            b_tokens: list[str] = []
            for article in chapter.articles:
                a_tokens = tokenize(article.text)
                b_tokens.extend(a_tokens)
                self._article_tokens_by_key[(chapter.number, article.number)] = (
                    Counter(a_tokens),
                    len(a_tokens),
                )
                article_doc_sets.append(set(a_tokens))
                article_lengths.append(len(a_tokens))
            b_counter = Counter(b_tokens)
            self._chapter_title_tokens.append(t_counter)
            self._chapter_body_tokens.append(b_counter)
            chapter_doc_sets.append(set(t_counter.keys()) | set(b_counter.keys()))

        self._chapter_idf = _compute_idf(chapter_doc_sets)
        self._chapter_body_lengths = [sum(c.values()) for c in self._chapter_body_tokens]
        self._avg_chapter_body_len = (
            sum(self._chapter_body_lengths) / len(self._chapter_body_lengths)
            if self._chapter_body_lengths
            else 1.0
        )

        self._article_idf = _compute_idf(article_doc_sets)
        self._avg_article_len = (
            sum(article_lengths) / len(article_lengths) if article_lengths else 1.0
        )

    @property
    def index(self) -> RegulationIndex:
        return self._index

    def _select_chapter(self, query_weights: dict[str, float]) -> Chapter | None:
        if not self._index.chapters or not query_weights:
            return None

        best_chapter: Chapter | None = None
        best_score = 0.0

        for idx, chapter in enumerate(self._index.chapters):
            title_score = 0.0
            for term, q_weight in query_weights.items():
                if self._chapter_title_tokens[idx].get(term, 0) > 0:
                    title_score += q_weight * _TITLE_WEIGHT * self._chapter_idf.get(term, 1.0)

            body_score = _bm25_score(
                query_weights,
                self._chapter_body_tokens[idx],
                self._chapter_body_lengths[idx],
                self._avg_chapter_body_len,
                self._chapter_idf,
            )
            total_score = title_score + body_score
            if total_score > best_score:
                best_score = total_score
                best_chapter = chapter

        if best_chapter is None or best_score < _MIN_CHAPTER_SCORE:
            return None
        return best_chapter

    def _select_articles(
        self,
        chapter: Chapter,
        query_weights: dict[str, float],
        *,
        max_articles: int = 2,
    ) -> tuple[Article, ...]:
        if not chapter.articles or max_articles <= 0:
            return ()

        scored: list[tuple[float, Article]] = []
        for article in chapter.articles:
            counts, length = self._article_tokens_by_key[(chapter.number, article.number)]
            score = _bm25_score(
                query_weights,
                counts,
                length,
                self._avg_article_len,
                self._article_idf,
            )
            scored.append((score, article))

        scored.sort(key=lambda item: (-item[0], item[1].number))

        top_score, top_article = scored[0]
        if top_score <= 0.0:
            return (chapter.articles[0],)

        selected = [top_article]
        for candidate_score, candidate_article in scored[1:max_articles]:
            if candidate_score > 0.0 and candidate_score >= _SECOND_ARTICLE_RATIO * top_score:
                selected.append(candidate_article)

        return tuple(selected)

    def search(
        self,
        query: str,
        *,
        max_articles: int = 2,
    ) -> RegulationSearchResult | None:
        """Search the regulation in two stages: chapter first, then up to 2 articles inside it."""
        tokens = tokenize(query)
        if not tokens:
            return None
        query_weights = _expand_query(tokens)

        chapter = self._select_chapter(query_weights)
        if chapter is None:
            return None

        articles = self._select_articles(chapter, query_weights, max_articles=max_articles)
        if not articles:
            return None

        return RegulationSearchResult(
            chapter_number=chapter.number,
            chapter_title=chapter.title,
            articles=articles,
        )
