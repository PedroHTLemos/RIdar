from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from ridar.core.config import BACKEND_DIR
from ridar.ingest.catalog import (
    CatalogError,
    SourceEntry,
    check_known_tickers,
    load_catalog,
)

VALID = """
sources:
  - ticker: WEGE3
    fiscal_year: 2026
    fiscal_quarter: 2
    quarter_label: "2T26"
    published_at: 2026-07-22
    source_url: "https://files.example.invalid/weg-2t26.pdf"
"""


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_loads_valid_catalog(tmp_path: Path) -> None:
    entries = load_catalog(_write(tmp_path, VALID))

    assert len(entries) == 1
    assert entries[0].ticker == "WEGE3"
    assert entries[0].published_at == date(2026, 7, 22)


def test_real_catalog_is_valid() -> None:
    entries = load_catalog(BACKEND_DIR / "data" / "sources.yaml")

    assert {(e.ticker, e.quarter_label) for e in entries} == {
        ("WEGE3", "2T26"),
        ("WEGE3", "3T26"),
        ("PETR4", "2T26"),
        ("PETR4", "3T26"),
        ("ITUB4", "2T26"),
        ("ITUB4", "3T26"),
        ("MGLU3", "2T26"),
        ("MGLU3", "3T26"),
    }


@pytest.mark.parametrize(
    ("old", "new"),
    [
        # rótulo de outro trimestre (fiscal_quarter continua 2)
        ('quarter_label: "2T26"', 'quarter_label: "1T26"'),
        # fiscal_quarter fora de 1 a 4
        ("fiscal_quarter: 2", "fiscal_quarter: 5"),
        # URL que não é https
        ("https://files.example.invalid", "http://files.example.invalid"),
        ("https://files.example.invalid", "ftp://files.example.invalid"),
    ],
)
def test_rejects_invalid_fields(tmp_path: Path, old: str, new: str) -> None:
    assert old in VALID
    with pytest.raises(CatalogError):
        load_catalog(_write(tmp_path, VALID.replace(old, new)))


def test_rejects_duplicate_entries(tmp_path: Path) -> None:
    entry = VALID.split("sources:\n", 1)[1]
    text = "sources:\n" + entry + entry
    with pytest.raises(CatalogError, match="duplicada"):
        load_catalog(_write(tmp_path, text))


def test_rejects_unknown_ticker() -> None:
    entry = SourceEntry(
        ticker="XXXX3",
        fiscal_year=2026,
        fiscal_quarter=2,
        quarter_label="2T26",
        published_at=date(2026, 7, 22),
        source_url="https://files.example.invalid/x.pdf",
    )
    with pytest.raises(CatalogError, match="XXXX3"):
        check_known_tickers([entry], {"WEGE3", "MGLU3"})


def _page_entry(first_page: int = 1, last_page: int | None = None) -> SourceEntry:
    return SourceEntry(
        ticker="ITUB4",
        fiscal_year=2026,
        fiscal_quarter=2,
        quarter_label="2T26",
        published_at=date(2026, 8, 3),
        source_url="https://www.itau.com.br/download-file/exemplo",
        first_page=first_page,
        last_page=last_page,
    )


def test_page_range_is_the_whole_document_when_pages_are_missing() -> None:
    assert _page_entry().page_range is None


def test_page_range_is_inclusive_when_pages_are_given() -> None:
    assert _page_entry(first_page=1, last_page=33).page_range == (1, 33)


def test_first_page_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        _page_entry(first_page=0, last_page=5)


def test_last_page_before_first_page_is_rejected() -> None:
    with pytest.raises(ValidationError, match="não pode ser menor"):
        _page_entry(first_page=5, last_page=4)


def test_itub4_releases_stop_at_the_end_of_the_management_analysis() -> None:
    entries = load_catalog(BACKEND_DIR / "data" / "sources.yaml")

    itub4 = [e for e in entries if e.ticker == "ITUB4"]

    assert len(itub4) == 2
    assert all(e.page_range == (1, 33) for e in itub4)
