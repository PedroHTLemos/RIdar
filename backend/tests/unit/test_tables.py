from ridar.ingest.tables import name_columns, name_variations, resolve_unit, shape_table


def _resolve(**overrides: object) -> tuple[str, str, int | None] | None:
    args: dict[str, object] = {
        "page": 2,
        "caption": None,
        "header_text": "",
        "preceding": None,
        "page_unit": None,
        "document_unit": None,
    }
    args.update(overrides)
    return resolve_unit(**args)  # type: ignore[arg-type]


def test_unit_in_table_caption_or_header_wins() -> None:
    assert _resolve(caption="Em R$ milhões", page_unit="R$ mil") == (
        "R$ milhões",
        "table",
        None,
    )
    assert _resolve(header_text="2T26 (R$ mil)", document_unit=("R$ bilhões", 1)) == (
        "R$ mil",
        "table",
        None,
    )


def test_unit_above_the_table_comes_before_page_and_document() -> None:
    assert _resolve(preceding="Valores em R$ mil", page_unit="R$ milhões") == (
        "R$ mil",
        "above",
        2,
    )


def test_unit_declared_elsewhere_on_the_same_page() -> None:
    # Caso do 3T26: "em milhares de reais (R$ mil)" aparece na página, não logo acima.
    assert _resolve(page_unit="R$ mil", preceding="Destaques") == ("R$ mil", "page", 2)


def test_unit_falls_back_to_first_declaration_in_the_document() -> None:
    assert _resolve(document_unit=("R$ mil", 1)) == ("R$ mil", "document", 1)


def test_no_declaration_anywhere_means_no_unit() -> None:
    assert _resolve(caption="Crescimento de 5,7%") is None


def test_variation_columns_take_the_two_periods_before_them() -> None:
    header = ["Indicador", "3T26", "2T26", "AH%", "3T25", "AH%", "09M26", "09M25", "AH%"]
    rows = [["Receita", "1", "2", "3", "4", "5", "6", "7", "8"]]

    headers, _ = shape_table(header, rows)

    assert headers == [
        "3T26",
        "2T26",
        "AH% 3T26 vs 2T26",
        "3T25",
        "AH% 3T26 vs 3T25",
        "09M26",
        "09M25",
        "AH% 09M26 vs 09M25",
    ]


def test_variation_rows_are_named_like_columns() -> None:
    rows = [["3T26", "1"], ["2T26", "2"], ["Δ%", "3"], ["3T25", "4"], ["Δ%", "5"]]

    _, shaped = shape_table(["Indicador", "Valor"], rows)

    assert [row[0] for row in shaped] == [
        "3T26",
        "2T26",
        "Δ% 3T26 vs 2T26",
        "3T25",
        "Δ% 3T26 vs 3T25",
    ]


def test_label_column_name_is_not_a_value_column() -> None:
    headers, shaped = shape_table(
        ["ROL", "Mercado Interno", "Mercado Externo"], [["3T26", "1", "2"]]
    )

    assert headers == ["Mercado Interno", "Mercado Externo"]
    assert shaped == [["3T26", "1", "2"]]


def test_empty_label_header_is_dropped_and_empty_value_header_is_numbered() -> None:
    headers, _ = shape_table(["", "2T26", ""], [["Receita", "1", "2"]])

    assert headers == ["2T26", "coluna 3"]


def test_label_with_another_currency_is_kept_as_is() -> None:
    _, shaped = shape_table(["", "2T26"], [["Mercado Externo em US$", "1"]])

    assert shaped[0][0] == "Mercado Externo em US$"


def test_variation_without_a_period_before_keeps_its_name() -> None:
    assert name_variations(["AH%", "2T26"]) == ["AH%", "2T26"]


def test_dollar_caption_wins_over_a_real_declaration_on_the_page() -> None:
    # Caso do 3T26: legenda "(em US$)" e a página declara "R$ milhões" em outro gráfico.
    assert _resolve(caption="Receita por região (em US$)", page_unit="R$ milhões") == (
        "US$",
        "table",
        None,
    )


def test_magalu_var_columns_are_named_by_the_two_periods_before_them() -> None:
    headers, _ = shape_table(
        ["Indicador", "2T26", "2T25", "Var(%)", "1S26", "1S25", "Var(%)"],
        [["Receita", "1", "2", "3", "4", "5", "6"]],
    )

    assert headers == [
        "2T26",
        "2T25",
        "Var% 2T26 vs 2T25",
        "1S26",
        "1S25",
        "Var% 1S26 vs 1S25",
    ]


def test_var_spelling_variants_are_all_horizontal_variations() -> None:
    names = ["2T26", "2T25", "Var.(%)", "1S26", "1S25", "Var %", "3T26", "3T25", "Var. %"]

    named = name_columns(names)

    assert named[2] == "Var% 2T26 vs 2T25"
    assert named[5] == "Var% 1S26 vs 1S25"
    assert named[8] == "Var% 3T26 vs 3T25"


def test_share_columns_take_the_period_on_their_left_and_are_not_variations() -> None:
    names = ["2T26", "A.V.(%)", "2T25", "AV", "jun/26", "Part(%)", "jun/25", "Part(%)"]

    named = name_columns(names)

    assert named == [
        "2T26",
        "AV% 2T26",
        "2T25",
        "AV% 2T25",
        "jun/26",
        "Part% jun/26",
        "jun/25",
        "Part% jun/25",
    ]


def test_var_with_only_one_period_before_keeps_its_name() -> None:
    assert name_columns(["2T26", "Var(%)"]) == ["2T26", "Var(%)"]


def test_var_after_columns_that_are_not_periods_keeps_its_name() -> None:
    names = ["Ajustes Não Recorrentes", "Mercado Interno", "Var(%)"]

    assert name_columns(names) == names


def test_share_without_a_period_on_its_left_keeps_its_name() -> None:
    assert name_columns(["AV", "2T26"]) == ["AV", "2T26"]


def test_ah_columns_keep_the_previous_naming() -> None:
    assert name_columns(["3T26", "2T26", "AH%"]) == ["3T26", "2T26", "AH% 3T26 vs 2T26"]
