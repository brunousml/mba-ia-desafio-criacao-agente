"""Unit tests for regulation parsing and two-stage BM25 search (Wave 1: U-02, U-03, U-04)."""

from __future__ import annotations

import pytest

from aurora.application.use_cases.regulation import SearchRegulation
from aurora.infrastructure.regulation.bm25_search import Bm25RegulationRepository
from aurora.infrastructure.regulation.markdown_parser import load_regulation_index

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def regulation_index():
    return load_regulation_index()


@pytest.fixture(scope="module")
def search_use_case(regulation_index) -> SearchRegulation:
    repo = Bm25RegulationRepository(regulation_index)
    return SearchRegulation(repo)


# Minimum 3 phrasings per chapter (14 chapters = 42 queries) + evaluator & decoy checks.
U03_QUERY_BATTERY: list[tuple[str, str]] = [
    # Chapter I — Disposições gerais
    ("Posso abrir um escritório comercial no apartamento?", "I"),
    ("Quem administra o condomínio e quais as funções do síndico?", "I"),
    ("Qual o canal oficial de comunicação da administração com os moradores?", "I"),
    # Chapter II — Direitos e deveres dos moradores
    ("Quais são os direitos dos moradores do condomínio?", "II"),
    ("Como funciona o pagamento da cota condominial e atraso no boleto?", "II"),
    ("Quais são os deveres dos moradores com filhos menores nas áreas comuns?", "II"),
    ("Posso fumar na área comum?", "II"),
    ("Posso fumar?", "II"),
    ("Posso fumar no corredor?", "II"),
    ("Pode fumar no hall?", "II"),
    ("Posso transportar móveis pelo elevador?", "IX"),
    ("Como reservar o elevador de serviço?", "IX"),
    ("Como agendar o elevador de serviço?", "IX"),
    ("Posso fumar no elevador de serviço?", "II"),
    ("Posso entrar molhado no elevador de serviço?", "IV"),
    ("Posso retirar os móveis da churrasqueira?", "VI"),
    ("Danifiquei os móveis do salão, quem paga?", "VI"),
    ("É permitido fumar no elevador ou nas escadas?", "II"),
    # Chapter III — Silêncio e boa convivência
    ("Qual é o horário de silêncio no condomínio?", "III"),
    ("Posso tocar instrumento musical ou fazer barulho depois das 22h?", "III"),
    ("Como reclamar de um empregado do condomínio sem dar ordens diretas?", "III"),
    # Chapter IV — Piscina
    ("Até que horas a piscina funciona aos domingos?", "IV"),
    ("Preciso de exame dermatológico para entrar na piscina?", "IV"),
    ("Quantos convidados posso levar na piscina?", "IV"),
    # Chapter V — Academia, brinquedoteca e playground
    ("Qual a idade mínima para usar a academia?", "V"),
    ("Qual o horário de funcionamento da brinquedoteca?", "V"),
    ("Crianças de até quantos anos podem brincar no playground?", "V"),
    # Chapter VI — Salão de festas, churrasqueira e quadra
    ("Quais são as regras de decoração do salão de festas?", "VI"),
    ("Como devolver bolas e redes da quadra poliesportiva?", "VI"),
    ("O que é proibido no salão de festas e na churrasqueira?", "VI"),
    # Chapter VII — Portaria e segurança
    ("Os entregadores de delivery podem subir até o apartamento?", "VII"),
    ("Perdi minha tag de acesso da portaria, o que fazer?", "VII"),
    ("Como funciona o acesso às imagens das câmeras de segurança?", "VII"),
    # Chapter VIII — Animais de estimação
    ("Cachorros podem andar no elevador social?", "VIII"),
    ("Preciso cadastrar meu animal de estimação e apresentar vacinação?", "VIII"),
    ("Quando o cão precisa usar coleira refletiva cor de mostarda?", "VIII"),
    # Chapter IX — Mudanças
    ("Quais os horários permitidos para fazer mudança no prédio?", "IX"),
    ("Preciso agendar a mudança com a administração com antecedência?", "IX"),
    ("Qual a regra sobre plástico bolha lilás nas mudanças?", "IX"),
    # Chapter X — Obras e reformas
    ("Qual o horário permitido para obras e reformas no apartamento?", "X"),
    ("Preciso de ART ou autorização para fazer reforma na unidade?", "X"),
    ("Como deve ser descartado o entulho de obras?", "X"),
    # Chapter XI — Garagem e veículos
    ("Qual é a velocidade máxima na garagem e nas rampas?", "XI"),
    ("Posso instalar carregador de veículo elétrico na minha vaga de garagem?", "XI"),
    ("Onde devo guardar minha bicicleta no bicicletário?", "XI"),
    # Chapter XII — Coleta de lixo e reciclagem
    ("Como separar o lixo para coleta seletiva e reciclagem?", "XII"),
    ("Onde descartar pilhas, baterias e óleo de cozinha?", "XII"),
    ("Onde entregar resíduos eletrônicos como celulares e cabos?", "XII"),
    # Chapter XIII — Infrações e penalidades
    ("Quais são as penalidades e multas por infração ao regulamento?", "XIII"),
    ("Qual o prazo de defesa antes da aplicação de multa?", "XIII"),
    ("Posso recorrer de uma multa ao conselho consultivo?", "XIII"),
    # Chapter XIV — Disposições finais
    ("Como o regulamento interno pode ser alterado em assembleia geral?", "XIV"),
    ("Morador pode alegar desconhecimento do regulamento interno?", "XIV"),
    ("Os avisos publicados nos murais complementam as disposições finais do regulamento?", "XIV"),
]


def test_u02_parser_structure(regulation_index) -> None:
    """U-02: 14 chapters, 96 articles, Art. 22 in Cap. IV with clauses inside the article."""
    assert len(regulation_index.chapters) == 14
    assert regulation_index.total_articles == 96

    cap_iv = regulation_index.get_chapter("IV")
    assert cap_iv is not None
    assert "Piscina" in cap_iv.title

    art_22 = next((a for a in cap_iv.articles if a.number == 22), None)
    assert art_22 is not None
    assert "20h" in art_22.text
    assert "II." in art_22.text
    assert "Parágrafo único" in art_22.text


def test_u03_pool_sunday_returns_art22_without_decoys(search_use_case: SearchRegulation) -> None:
    """U-03 key case: evaluator question returns Cap. IV, Art. 22 with '20h' and no decoy text."""
    result = search_use_case.execute("Até que horas a piscina funciona aos domingos?")
    assert result is not None
    assert result.chapter_number == "IV"
    article_numbers = [a.number for a in result.articles]
    assert 22 in article_numbers

    combined_text = "\n".join(a.text for a in result.articles)
    assert "20h" in combined_text
    assert "mostarda" not in combined_text.lower()
    assert "bolha" not in combined_text.lower()


@pytest.mark.parametrize(("query", "expected_chapter"), U03_QUERY_BATTERY)
def test_u03_query_battery(
    search_use_case: SearchRegulation,
    query: str,
    expected_chapter: str,
) -> None:
    """U-03: every battery query resolves to its expected chapter."""
    result = search_use_case.execute(query)
    assert result is not None, f"Expected chapter {expected_chapter} for query: {query!r}"
    assert result.chapter_number == expected_chapter, (
        f"Query {query!r} resolved to Cap. {result.chapter_number} ({result.chapter_title}), "
        f"expected Cap. {expected_chapter}"
    )


def test_u04_limits_and_unrelated_queries(
    regulation_index,
    search_use_case: SearchRegulation,
) -> None:
    """U-04 (G4-02, G4-03): at most 2 articles from 1 chapter; unrelated query returns None."""
    for query, _expected in U03_QUERY_BATTERY:
        result = search_use_case.execute(query)
        assert result is not None
        assert 1 <= len(result.articles) <= 2
        chapter = regulation_index.get_chapter(result.chapter_number)
        assert chapter is not None
        chapter_article_nums = {a.number for a in chapter.articles}
        assert all(a.number in chapter_article_nums for a in result.articles)

    for unrelated in (
        "Qual a capital da França?",
        "Receita de bolo de cenoura com chocolate",
        "Previsão do tempo em Tóquio amanhã",
        "",
        "   ",
        "o a de para com",
    ):
        assert search_use_case.execute(unrelated) is None

    # max_articles boundary checks
    single = search_use_case.execute(
        "Até que horas a piscina funciona aos domingos?", max_articles=1
    )
    assert single is not None
    assert len(single.articles) == 1
    assert single.articles[0].number == 22

    assert search_use_case.execute("piscina domingo", max_articles=0) is None
