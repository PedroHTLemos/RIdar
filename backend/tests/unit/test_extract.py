from pathlib import Path

from ridar.ingest.extract import extract_document
from tests.pdf_factory import PageSpec, make_pdf


def _sample_pdf(tmp_path: Path) -> Path:
    pages = [
        PageSpec(lines=("RELEASE DE RESULTADOS", "2T 2026", "Texto de abertura do release.")),
        PageSpec(
            lines=("Valores em R$ milhoes", "Comentario sobre a receita."),
            table=(
                ("Indicador", "2T26", "1T26"),
                ("Receita liquida", "10143,6", "9470,0"),
                ("EBITDA", "2212,6", "2100,0"),
            ),
        ),
    ]
    path = tmp_path / "sample.pdf"
    path.write_bytes(make_pdf(pages))
    return path


def test_page_numbers_start_at_one_and_count_pages(tmp_path: Path) -> None:
    doc = extract_document(_sample_pdf(tmp_path))

    assert doc.page_count == 2
    assert [p.number for p in doc.pages] == [1, 2]


def test_detects_quarter_on_first_page(tmp_path: Path) -> None:
    doc = extract_document(_sample_pdf(tmp_path))

    assert doc.first_page_quarter() == (2, 2026)


def test_table_is_structured_and_unit_detected(tmp_path: Path) -> None:
    doc = extract_document(_sample_pdf(tmp_path))
    tables = doc.pages[1].tables

    assert len(tables) == 1
    table = tables[0]
    assert table.page == 2
    assert table.index == 1
    assert table.header == ["Indicador", "2T26", "1T26"]
    assert table.rows == [["Receita liquida", "10143,6", "9470,0"], ["EBITDA", "2212,6", "2100,0"]]
    assert table.unit == "R$ milhões"


def test_table_text_is_not_duplicated_in_page_text(tmp_path: Path) -> None:
    doc = extract_document(_sample_pdf(tmp_path))
    page = doc.pages[1]

    assert "Comentario sobre a receita." in page.text
    assert "10143,6" not in page.text
    assert "Receita liquida" not in page.text


def test_brazilian_numbers_are_kept_as_text(tmp_path: Path) -> None:
    doc = extract_document(_sample_pdf(tmp_path))

    assert doc.pages[1].tables[0].rows[0][1] == "10143,6"
