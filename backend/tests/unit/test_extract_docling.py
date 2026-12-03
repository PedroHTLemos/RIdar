"""Testa o adaptador do docling com um PDF sintético. Só roda com `--group ingest`."""

import pytest

pytest.importorskip("docling")

from pathlib import Path  # noqa: E402

from ridar.ingest.blocks import TableBlock, TextBlock  # noqa: E402
from ridar.ingest.extract import extract_document  # noqa: E402
from tests.pdf_factory import PageSpec, make_pdf  # noqa: E402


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


def test_docling_produces_text_and_table_blocks(tmp_path: Path) -> None:
    doc = extract_document(_sample_pdf(tmp_path))

    assert doc.page_count == 2
    assert doc.quarter_in_pages((1,)) == (2, 2026)
    tables = [b for b in doc.blocks if isinstance(b, TableBlock)]
    assert len(tables) == 1
    assert tables[0].page == 2
    assert any("10143,6" in cell for row in tables[0].rows for cell in row)


def test_table_values_do_not_repeat_in_text_blocks(tmp_path: Path) -> None:
    doc = extract_document(_sample_pdf(tmp_path))
    text = " ".join(b.text for b in doc.blocks if isinstance(b, TextBlock))

    assert "Comentario sobre a receita." in text
    assert "10143,6" not in text
    assert "9470,0" not in text
