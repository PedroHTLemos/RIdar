from ridar.rag.excerpt import (
    EXCERPT_MAX_CHARS,
    build_excerpt,
    chunk_unit,
    sentence_for_marker,
    strip_header,
)

HEADER = (
    "Seção: Mensagem da Administração\n"
    "Tabela 1 da página 1: sem título\n"
    "Unidade: R$ mil (declarada na página 1)\n"
    "Colunas: 3T26 | 2T26\n"
)


def test_header_lines_are_removed_from_the_excerpt() -> None:
    assert strip_header(HEADER + "Receita Líquida | 3T26: 10.860.809") == (
        "Receita Líquida | 3T26: 10.860.809"
    )


def test_window_is_centred_on_the_number_cited_in_the_sentence() -> None:
    filler = "Texto de apoio sem valores relevantes. " * 40
    content = HEADER + filler + "A receita líquida foi de R$ 10.860.809 mil no trimestre. " + filler
    answer = "A receita líquida foi de R$ 10.860.809 mil [1]."

    excerpt = build_excerpt(content, answer, 1)

    assert "10.860.809" in excerpt
    assert len(excerpt) <= EXCERPT_MAX_CHARS + 2  # +2 pelas reticências
    assert excerpt.startswith("…") and excerpt.endswith("…")
    assert not excerpt.startswith("Seção:")


def test_number_is_taken_from_the_sentence_that_has_the_marker() -> None:
    content = "Lucro líquido de 12.164 milhões. " + "x " * 500 + "Retorno de 24,3% no trimestre."
    answer = "O lucro foi R$ 12.164 milhões. O retorno foi 24,3% [2]."

    assert sentence_for_marker(answer, 2) == "O retorno foi 24,3%."
    assert "24,3%" in build_excerpt(content, answer, 2)


def test_without_the_number_the_excerpt_starts_at_the_body_without_header() -> None:
    content = HEADER + "Texto que não traz o valor citado. " * 60
    excerpt = build_excerpt(content, "Resposta sem número [1].", 1)

    assert excerpt.startswith("Texto que não traz")
    assert len(excerpt) <= EXCERPT_MAX_CHARS


def test_short_chunk_is_returned_whole_without_header() -> None:
    assert build_excerpt(HEADER + "Curto.", "Curto [1].", 1) == "Curto."


def test_chunk_unit_reads_the_resolved_unit_without_origin() -> None:
    content = (
        "Seção: Resultado\n"
        "Tabela 2 da página 5: Receita\n"
        "Unidade: R$ mil (declarada na tabela)\n"
        "Colunas: Rótulo | 3T26\n"
        "Receita | 10.860.809"
    )

    assert chunk_unit(content) == "R$ mil"
    assert (
        chunk_unit("Unidade: US$ milhões (texto acima da tabela, página 4)\nLinha") == "US$ milhões"
    )


def test_chunk_unit_is_none_without_the_header_line() -> None:
    assert chunk_unit("Receita Operacional Líquida | 3T26: 10.860.809") is None
