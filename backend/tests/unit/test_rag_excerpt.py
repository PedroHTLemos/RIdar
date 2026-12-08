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


ND11_CHUNK = (
    "Seção: Análise Gerencial da Operação > Qualidade do Crédito\nAnálise Gerencial da "
    "Operação > Qualidade do Crédito A partir do primeiro trimestre de 2025, passamos a "
    "divulgar a carteira de crédito reestruturada de acordo com os requerimentos da "
    "Resolução CMN N° 4.966/21. Esta carteira é composta por operações de crédito e títulos"
    " em que houve alteração significativa nas condições originais do contrato em "
    "decorrência da deterioração da sua qualidade creditícia, e apresentou um aumento de "
    "1,7% comparado ao segundo trimestre de 2026. A carteira renegociada de crédito e TVM "
    "(que inclui a carteira reestruturada) apresentou um aumento de 1,7% em relação ao "
    "trimestre anterior e redução de 3,6% em relação ao mesmo período do ano anterior, "
    "fechando o terceiro trimestre de 2026 em R$ 37,0 bilhões. O programa Desenrola "
    "impactou o crescimento do trimestre em aproximadamente R$ 200 milhões na carteira "
    "renegociada dos Negócios de Varejo no Brasil. Contudo, a relação entre a carteira "
    "renegociada sobre a carteira total permanece em 2,6%. O indicador de NPL Creation "
    "sobre carteira de crédito manteve-se estável em relação ao tri- mestre anterior, "
    "fechando em 0,8%. O NPL Creation encerrou o terceiro trimestre em R$ 10.837 milhões, "
    "alinhado com a dinâmica de crescimento da carteira. A baixa de carteiras de crédito "
    "para prejuízo (write-off) aumentou 2,7% em relação ao trimestre anterior, crescimento "
    "relacionado aos Negócios de Varejo."
)


def test_anchor_skips_years_and_prefers_values_with_separator() -> None:
    # Caso real (nd11): a frase cita "2026" antes de "R$ 10.837 milhões". O ano não é âncora.
    answer = (
        "O NPL Creation do Itaú Unibanco encerrou o terceiro trimestre de 2026 "
        "em R$ 10.837 milhões [1]."
    )

    excerpt = build_excerpt(ND11_CHUNK, answer, 1)

    assert "10.837" in excerpt
    assert len(excerpt) <= EXCERPT_MAX_CHARS + 2


def test_anchor_prefers_percent_over_a_bare_number() -> None:
    content = (
        "Texto de apoio. " * 40 + "Lucro de 12 meses. " + "x " * 300 + "Margem de 24,3% no período."
    )
    answer = "A margem foi de 24,3% no período, em 12 meses [1]."
    assert "24,3%" in build_excerpt(content, answer, 1)


def test_table_with_unit_in_the_header_keeps_the_unit_out_of_the_excerpt_and_in_citation() -> None:
    rows = "\n".join(f"Linha {i} | 3T26: {i * 1000:,}".replace(",", ".") for i in range(1, 80))
    content = (
        "Seção: Demonstração de Resultado\n"
        "Tabela 4 da página 7: Receita\n"
        "Unidade: US$ milhões (declarada na tabela)\n"
        "Colunas: Rótulo | 3T26\n" + rows
    )
    answer = "A linha 40 somou 40.000 [1]."

    excerpt = build_excerpt(content, answer, 1)

    assert "Unidade:" not in excerpt
    assert "40.000" in excerpt
    assert chunk_unit(content) == "US$ milhões"
