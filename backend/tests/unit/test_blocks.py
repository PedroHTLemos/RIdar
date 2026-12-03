import pytest

from ridar.ingest.blocks import ExtractedDocument, TableBlock, TextBlock, find_quarter, find_unit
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


def test_first_page_quarter_uses_page_one_text_only() -> None:
    doc = ExtractedDocument(
        page_count=2,
        blocks=[
            TextBlock(page=1, section=None, text="Release 3T 2026"),
            TextBlock(page=2, section=None, text="Comparado com 2T26"),
        ],
    )

    assert doc.first_page_quarter() == (3, 2026)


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

    assert doc.first_page_quarter() is None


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
