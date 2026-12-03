from ridar.ingest.blocks import ExtractedDocument, TableBlock, TextBlock, UnitSource
from ridar.ingest.chunking import (
    MAX_TOKENS,
    OVERLAP_TOKENS,
    ChunkRecord,
    build_chunks,
    estimate_tokens,
    split_text,
    table_chunks,
)


def _table(
    rows: int,
    *,
    page: int = 2,
    title: str | None = "Resultado consolidado",
    unit: str | None = "R$ mil",
    section: str | None = "Desempenho",
    unit_source: UnitSource | None = "page",
) -> TableBlock:
    data = [[f"Item {i}", f"{i * 1000},5", f"{i * 900},0"] for i in range(1, rows + 1)]
    return TableBlock(
        page=page,
        section=section,
        index=1,
        title=title,
        unit=unit,
        headers=["2T26", "1T26"],
        rows=data,
        unit_source=unit_source,
        unit_page=page if unit_source == "page" else None,
    )


def _doc(*blocks: TextBlock | TableBlock) -> ExtractedDocument:
    return ExtractedDocument(page_count=3, blocks=list(blocks))


def _build(doc: ExtractedDocument) -> list[ChunkRecord]:
    return build_chunks(doc, ticker="WEGE3", fiscal_year=2026, fiscal_quarter=3)


def test_token_estimate_is_chars_over_four_rounded_up() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("abcde") == 2


def test_short_text_is_one_chunk() -> None:
    assert split_text("uma frase curta") == ["uma frase curta"]


def test_long_text_respects_max_tokens() -> None:
    text = " ".join(f"palavra{i}" for i in range(3000))

    chunks = split_text(text)

    assert len(chunks) > 1
    assert all(estimate_tokens(chunk) <= MAX_TOKENS for chunk in chunks)


def test_consecutive_text_chunks_overlap() -> None:
    text = " ".join(f"palavra{i}" for i in range(3000))

    chunks = split_text(text)

    for previous, current in zip(chunks, chunks[1:], strict=False):
        tail = previous.split()[-30:]
        head = current.split()[:5]
        assert head[0] in tail
        assert set(head) <= set(tail)


def test_overlap_must_be_smaller_than_max() -> None:
    try:
        split_text("texto", max_tokens=10, overlap=10)
    except ValueError:
        return
    raise AssertionError("esperava ValueError")


def test_text_chunk_starts_with_section_title() -> None:
    doc = _doc(TextBlock(page=1, section="Mensagem da administração", text="Receita forte."))

    chunks = _build(doc)

    assert len(chunks) == 1
    assert chunks[0].kind == "text"
    assert chunks[0].content == "Seção: Mensagem da administração\nReceita forte."


def test_consecutive_blocks_of_same_page_and_section_share_a_chunk() -> None:
    doc = _doc(
        TextBlock(page=1, section="Resultados", text="primeiro parágrafo"),
        TextBlock(page=1, section="Resultados", text="segundo parágrafo"),
    )

    chunks = _build(doc)

    assert len(chunks) == 1
    assert "primeiro parágrafo segundo parágrafo" in chunks[0].content


def test_text_never_crosses_pages() -> None:
    doc = _doc(
        TextBlock(page=1, section=None, text="texto da página um"),
        TextBlock(page=2, section=None, text="texto da página dois"),
    )

    chunks = _build(doc)

    assert [c.page for c in chunks] == [1, 2]
    assert "dois" not in chunks[0].content


def test_small_table_is_one_whole_chunk_with_header_and_rows() -> None:
    chunks = _build(_doc(_table(rows=2)))

    assert [c.kind for c in chunks] == ["table"]
    content = chunks[0].content
    assert content.startswith("Seção: Desempenho\nTabela 1 da página 2: Resultado consolidado\n")
    assert "Unidade: R$ mil (declarada na página 2)\n" in content
    assert "Colunas: 2T26 | 1T26" in content
    assert "Item 1 | 2T26: 1000,5 | 1T26: 900,0" in content
    assert "Item 2 | 2T26: 2000,5 | 1T26: 1800,0" in content


def test_table_without_title_or_unit_uses_placeholders() -> None:
    table = _table(rows=1, title=None, unit=None, section=None)

    content = table_chunks(table)[0]

    assert content.startswith("Tabela 1 da página 2: sem título\n")
    assert "Unidade:" not in content
    assert "Seção:" not in content


def test_empty_cells_are_left_out_of_row_text() -> None:
    table = TableBlock(
        page=1,
        section=None,
        index=1,
        title=None,
        unit=None,
        headers=["2T26", "1T26"],
        rows=[["Margem bruta", "", "18,2%"], ["", "1", "2"]],
    )

    content = table_chunks(table)[0]

    assert "Margem bruta | 1T26: 18,2%" in content
    assert "sem rótulo | 2T26: 1 | 1T26: 2" in content


def test_large_table_is_split_by_rows_repeating_header_title_and_unit() -> None:
    pieces = table_chunks(_table(rows=400))

    assert len(pieces) > 1
    for piece in pieces:
        assert piece.startswith("Seção: Desempenho\nTabela 1 da página 2: Resultado consolidado\n")
        assert "Unidade: R$ mil" in piece
        assert "Colunas: 2T26 | 1T26" in piece
        assert estimate_tokens(piece) <= MAX_TOKENS


def test_large_table_keeps_every_row_once_and_in_order() -> None:
    pieces = table_chunks(_table(rows=400))

    labels = [
        line.split(" |")[0]
        for piece in pieces
        for line in piece.splitlines()
        if line.startswith("Item ")
    ]
    assert labels == [f"Item {i}" for i in range(1, 401)]


def test_table_values_are_not_repeated_in_text_chunks() -> None:
    doc = _doc(
        TextBlock(page=2, section="Desempenho", text="A receita cresceu no trimestre."),
        _table(rows=1),
        TextBlock(page=2, section="Desempenho", text="Mais comentários sobre a margem."),
    )

    chunks = _build(doc)

    text_chunks = [c.content for c in chunks if c.kind == "text"]
    assert text_chunks
    assert not any("1000,5" in content for content in text_chunks)
    assert any("1000,5" in c.content for c in chunks if c.kind == "table")


def test_build_chunks_sets_metadata_and_sequential_index() -> None:
    doc = _doc(
        TextBlock(page=1, section=None, text="texto da página um"),
        TextBlock(page=2, section=None, text="texto da página dois"),
        _table(rows=2, page=2),
    )

    chunks = _build(doc)

    assert [c.chunk_index for c in chunks] == [0, 1, 2]
    assert [c.page for c in chunks] == [1, 2, 2]
    assert [c.kind for c in chunks] == ["text", "text", "table"]
    assert all(c.ticker == "WEGE3" and c.fiscal_year == 2026 for c in chunks)
    assert all(c.fiscal_quarter == 3 for c in chunks)
    assert all(c.token_count == estimate_tokens(c.content) for c in chunks)


def test_overlap_constant_is_documented_value() -> None:
    assert (MAX_TOKENS, OVERLAP_TOKENS) == (500, 50)


def test_unit_origin_is_shown_in_the_header() -> None:
    table = TableBlock(
        page=2,
        section=None,
        index=1,
        title=None,
        unit="R$ mil",
        headers=["2T26"],
        rows=[["Receita", "10143,6"]],
        unit_source="document",
        unit_page=1,
    )

    content = table_chunks(table)[0]

    assert "Unidade: R$ mil (declarada na página 1, primeira do documento)" in content


def test_variation_columns_are_named_by_their_periods_in_the_header() -> None:
    table = TableBlock(
        page=1,
        section=None,
        index=1,
        title=None,
        unit=None,
        headers=["3T26", "2T26", "AH% 3T26 vs 2T26", "3T25", "AH% 3T26 vs 3T25"],
        rows=[["Receita", "1", "2", "3", "4", "5"]],
    )

    content = table_chunks(table)[0]

    assert "Colunas: 3T26 | 2T26 | AH% 3T26 vs 2T26 | 3T25 | AH% 3T26 vs 3T25" in content
    assert "Receita | 3T26: 1 | 2T26: 2 | AH% 3T26 vs 2T26: 3" in content


def test_dollar_row_label_carries_the_table_scale_in_dollars() -> None:
    table = TableBlock(
        page=2,
        section=None,
        index=1,
        title=None,
        unit="R$ mil",
        headers=["3T26", "2T26"],
        rows=[["Mercado Externo em US$", "1.320.996", "1.221.392"], ["Receita", "10.860.809", "1"]],
        unit_source="table",
    )

    lines = table_chunks(table)[0].splitlines()

    assert "Mercado Externo em US$ (US$ mil) | 3T26: 1.320.996 | 2T26: 1.221.392" in lines
    assert "Receita | 3T26: 10.860.809 | 2T26: 1" in lines


def test_dollar_row_in_table_without_scale_is_only_dollars() -> None:
    table = TableBlock(
        page=2,
        section=None,
        index=1,
        title=None,
        unit="US$",
        headers=["3T26"],
        rows=[["Mercado Externo em US$", "1.320.996"]],
        unit_source="table",
    )

    assert "Mercado Externo em US$ (US$) | 3T26: 1.320.996" in table_chunks(table)[0]
