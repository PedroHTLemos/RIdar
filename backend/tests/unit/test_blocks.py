import pytest

from ridar.ingest.blocks import (
    ExtractedDocument,
    TableBlock,
    TextBlock,
    find_quarter,
    find_unit,
    resolve_quarter,
)
from ridar.ingest.extract import EXTRACTOR_NAME


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Valores em R$ mil", "R$ mil"),
        ("Receita (em R$ milhões)", "R$ milhões"),
        ("Receita em R$ milhoes", "R$ milhões"),
        ("Lucro em R$ bilhões", "R$ bilhões"),
        ("Proventos (em R$)", "R$"),
        ("Crescimento de 5,7%", None),
        ("", None),
        (None, None),
    ],
)
def test_find_unit(text: str | None, expected: str | None) -> None:
    assert find_unit(text) == expected


def test_find_quarter_accepts_both_formats() -> None:
    assert find_quarter("RELEASE DE RESULTADOS 2T 2026") == (2, 2026)
    assert find_quarter("resultado do 1T26") == (1, 2026)
    assert find_quarter("sem trimestre aqui") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Análise Gerencial | 3° Trimestre de 2026", (3, 2026)),
        ("Resultado do 3º trimestre de 2026", (3, 2026)),
        ("Resultados do terceiro trimestre de 2026", (3, 2026)),
        ("Segundo trimestre de 2026", (2, 2026)),
        ("quarto trimestre de 2025", (4, 2025)),
    ],
)
def test_find_quarter_accepts_ordinal_forms(text: str, expected: tuple[int, int]) -> None:
    assert find_quarter(text) == expected


def test_find_quarter_takes_the_first_mention_in_the_text() -> None:
    assert find_quarter("Divulgação 2T26; comparado com o terceiro trimestre de 2025") == (
        2,
        2026,
    )


def test_quarter_in_pages_uses_only_the_requested_pages() -> None:
    doc = ExtractedDocument(
        page_count=3,
        blocks=[
            TextBlock(page=1, section=None, text="Release sem trimestre"),
            TextBlock(page=2, section=None, text="Release 3T 2026"),
            TextBlock(page=3, section=None, text="Comparado com 2T26"),
        ],
    )

    assert doc.quarter_in_pages((1,)) is None
    assert doc.quarter_in_pages((1, 2, 3)) == (3, 2026)
    assert doc.quarter_in_pages((4,)) is None


def _doc(*texts: tuple[int, str]) -> ExtractedDocument:
    """Documento com um bloco de texto por (página, texto)."""
    return ExtractedDocument(
        page_count=3,
        blocks=[TextBlock(page=page, section=None, text=text) for page, text in texts],
    )


def _no_fallback() -> str:
    raise AssertionError("o texto do pdfplumber não devia ser lido")


def test_resolve_quarter_uses_docling_page_one_first() -> None:
    doc = _doc((1, "Release 3T26"), (3, "Comparado com 2T26"))

    assert resolve_quarter(doc, _no_fallback) == (3, 2026)


def test_resolve_quarter_uses_pdfplumber_page_one_before_docling_pages_two_and_three() -> None:
    doc = _doc((2, "Destaques 3T26"))

    assert resolve_quarter(doc, lambda: "RELATÓRIO DE DESEMPENHO 2T26") == (2, 2026)


def test_page_one_2t26_wins_over_page_three_3t26() -> None:
    doc = _doc((1, "RELATÓRIO DE DESEMPENHO 2T26"), (3, "estimativas para 3T26"))

    assert resolve_quarter(doc, _no_fallback) == (2, 2026)


def test_pdfplumber_2t26_wins_over_docling_page_three_3t26() -> None:
    doc = _doc((3, "estimativas para 3T26"))

    assert resolve_quarter(doc, lambda: "RELATÓRIO DE DESEMPENHO 2T26") == (2, 2026)


def test_docling_pages_two_and_three_are_used_only_as_last_resort() -> None:
    doc = _doc((2, "Sem trimestre"), (3, "Resultado do terceiro trimestre de 2026"))

    assert resolve_quarter(doc, lambda: "") == (3, 2026)


def test_resolve_quarter_is_none_when_nothing_is_found() -> None:
    doc = _doc((1, ""), (2, "sem trimestre"))

    assert resolve_quarter(doc, lambda: "") is None


def test_table_block_is_not_text_for_quarter_detection() -> None:
    doc = ExtractedDocument(
        page_count=1,
        blocks=[
            TableBlock(
                page=1,
                section=None,
                index=1,
                title="3T26",
                unit=None,
                headers=["x"],
                rows=[["y"]],
            )
        ],
    )

    assert doc.quarter_in_pages((1,)) is None


def test_extractor_name_is_the_pinned_docling_version() -> None:
    assert EXTRACTOR_NAME == "docling-2.156.0"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Receita em US$ mil", "US$ mil"),
        ("Exportações (US$ milhões)", "US$ milhões"),
        ("Receita em US$ bilhões", "US$ bilhões"),
        ("Tabela 2 - Receita no mercado externo (em US$)", "US$"),
        ("Receita (em R$ mil) e vendas (em US$)", "R$ mil"),
    ],
)
def test_find_unit_recognizes_dollars(text: str, expected: str) -> None:
    assert find_unit(text) == expected
