"""Regras sobre tabelas extraídas: de onde vem a unidade monetária.

Funções puras, sem o docling, para os testes rodarem no CI.
"""

from ridar.ingest.blocks import UnitSource, find_unit


def resolve_unit(
    *,
    page: int,
    caption: str | None,
    header_text: str,
    preceding: str | None,
    page_unit: str | None,
    document_unit: tuple[str, int] | None,
) -> tuple[str, UnitSource, int | None] | None:
    """Unidade da tabela e a origem dela, na ordem:

    1. legenda ou cabeçalho da própria tabela;
    2. texto logo acima da tabela, na mesma página;
    3. qualquer declaração de unidade na mesma página (page_unit);
    4. a primeira declaração de unidade do documento (document_unit = (unidade, página)).

    Devolve (unidade, origem, página da declaração), ou None se nada for encontrado.
    """
    unit = find_unit(caption) or find_unit(header_text)
    if unit:
        return unit, "table", None
    unit = find_unit(preceding)
    if unit:
        return unit, "above", page
    if page_unit:
        return page_unit, "page", page
    if document_unit:
        return document_unit[0], "document", document_unit[1]
    return None
