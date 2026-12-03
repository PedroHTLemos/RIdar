from datetime import date
from pathlib import Path

import pytest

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
