from ridar.ingest.tables import resolve_unit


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
