from ridar.ingest.chunking import (
    MAX_TOKENS,
    OVERLAP_TOKENS,
    build_chunks,
    estimate_tokens,
    split_text,
    table_chunks,
)
from ridar.ingest.extract import ExtractedDocument, ExtractedPage, ExtractedTable


def _table(rows: int, header: tuple[str, ...] = ("Indicador", "2T26", "1T26")) -> ExtractedTable:
    data = [[f"Item {i}", f"{i * 1000},5", f"{i * 900},0"] for i in range(1, rows + 1)]
    return ExtractedTable(page=3, index=1, header=list(header), rows=data, unit="R$ mil")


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
        assert estimate_tokens(" ".join(tail)) >= 1


def test_overlap_must_be_smaller_than_max() -> None:
    try:
        split_text("texto", max_tokens=10, overlap=10)
    except ValueError:
        return
    raise AssertionError("esperava ValueError")


def test_small_table_is_never_cut() -> None:
    table = _table(rows=20)

    pieces = table_chunks(table)

    assert len(pieces) == 1
    assert pieces[0].count("Linha ") == 20


def test_large_table_is_split_by_rows_with_repeated_header() -> None:
    table = _table(rows=400)

    pieces = table_chunks(table)

    assert len(pieces) > 1
    for piece in pieces:
        assert piece.startswith("Tabela 1 da página 3.")
        assert "Colunas: Indicador | 2T26 | 1T26" in piece
        assert estimate_tokens(piece) <= MAX_TOKENS + 5
    numbers = [
        int(line.split()[1])
        for piece in pieces
        for line in piece.splitlines()
        if line.startswith("Linha ")
    ]
    assert numbers == list(range(1, 401))


def test_table_text_has_row_column_and_unit() -> None:
    pieces = table_chunks(_table(rows=1))

    assert "Unidade: R$ mil." in pieces[0]
    assert "Linha 1 (Item 1): 2T26 = 1000,5; 1T26 = 900,0" in pieces[0]


def test_build_chunks_sets_metadata_and_sequential_index() -> None:
    doc = ExtractedDocument(
        page_count=2,
        pages=[
            ExtractedPage(number=1, text="texto da página um", tables=[]),
            ExtractedPage(number=2, text="texto da página dois", tables=[_table(rows=2)]),
        ],
    )

    chunks = build_chunks(doc, ticker="WEGE3", fiscal_year=2026, fiscal_quarter=2)

    assert [c.chunk_index for c in chunks] == [0, 1, 2]
    assert [c.page for c in chunks] == [1, 2, 2]
    assert [c.kind for c in chunks] == ["text", "text", "table"]
    assert all(c.ticker == "WEGE3" and c.fiscal_year == 2026 for c in chunks)
    assert all(c.fiscal_quarter == 2 for c in chunks)
    assert chunks[0].token_count == estimate_tokens(chunks[0].content)


def test_overlap_constant_is_documented_value() -> None:
    assert (MAX_TOKENS, OVERLAP_TOKENS) == (500, 50)
