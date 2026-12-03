"""Extração com pdfplumber: texto página a página (base 1) e tabelas estruturadas à parte.

Heurísticas documentadas:
- O texto de cada página exclui o conteúdo dentro das tabelas detectadas, para não duplicar.
- Uma tabela precisa de pelo menos 2 linhas não vazias (cabeçalho + 1 linha de dados).
- A unidade (R$ mil, R$ milhões, R$ bilhões) vem do cabeçalho da tabela ou do primeiro
  trecho "R$ ..." da página. Não há associação por proximidade, então páginas com
  unidades mistas podem receber a unidade errada.
- Números no formato brasileiro (10.143,6) são mantidos como texto, sem conversão.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pdfplumber

UNIT_RE = re.compile(r"R\$\s*(bilh(?:ões|oes)|milh(?:ões|oes)|mil)\b", re.IGNORECASE)
QUARTER_RE = re.compile(r"\b([1-4])T\s?(\d{4}|\d{2})\b")
UNIT_NAMES = {
    "mil": "R$ mil",
    "milhões": "R$ milhões",
    "milhoes": "R$ milhões",
    "bilhões": "R$ bilhões",
    "bilhoes": "R$ bilhões",
}


class ExtractionError(Exception):
    """PDF ilegível ou corrompido."""


@dataclass(frozen=True)
class ExtractedTable:
    page: int
    index: int
    header: list[str]
    rows: list[list[str]]
    unit: str | None


@dataclass(frozen=True)
class ExtractedPage:
    number: int
    text: str
    tables: list[ExtractedTable]


@dataclass(frozen=True)
class ExtractedDocument:
    page_count: int
    pages: list[ExtractedPage]

    def first_page_quarter(self) -> tuple[int, int] | None:
        """(trimestre, ano) do primeiro trecho 'NT AAAA' ou 'NTAA' da primeira página."""
        if not self.pages:
            return None
        match = QUARTER_RE.search(self.pages[0].text)
        if match is None:
            return None
        year = int(match[2]) if len(match[2]) == 4 else 2000 + int(match[2])
        return int(match[1]), year


def extract_document(pdf_path: Path) -> ExtractedDocument:
    try:
        with pdfplumber.open(pdf_path) as pdf:
            pages = [_extract_page(page, number) for number, page in enumerate(pdf.pages, 1)]
            page_count = len(pdf.pages)
    except Exception as exc:  # pdfminer lança várias exceções diferentes para PDFs ruins
        raise ExtractionError(
            f"não foi possível ler {pdf_path.name}: {type(exc).__name__}"
        ) from exc
    return ExtractedDocument(page_count=page_count, pages=pages)


def _extract_page(page: Any, number: int) -> ExtractedPage:
    found = page.find_tables()
    boxes = [table.bbox for table in found]
    full_text = page.extract_text() or ""
    page_unit = _find_unit(full_text)
    text = page.filter(lambda obj: not _inside_any(obj, boxes)).extract_text() or ""

    tables: list[ExtractedTable] = []
    for table in found:
        rows = [
            [_clean(cell) for cell in row]
            for row in (table.extract() or [])
            if row and any(cell for cell in row)
        ]
        if len(rows) < 2:
            continue
        header, data = rows[0], rows[1:]
        tables.append(
            ExtractedTable(
                page=number,
                index=len(tables) + 1,
                header=header,
                rows=data,
                unit=_find_unit(" ".join(header)) or page_unit,
            )
        )
    return ExtractedPage(number=number, text=text.strip(), tables=tables)


def _inside_any(obj: dict[str, float], boxes: list[tuple[float, float, float, float]]) -> bool:
    tolerance = 1.0
    for x0, top, x1, bottom in boxes:
        if (
            obj["x0"] >= x0 - tolerance
            and obj["x1"] <= x1 + tolerance
            and obj["top"] >= top - tolerance
            and obj["bottom"] <= bottom + tolerance
        ):
            return True
    return False


def _find_unit(text: str) -> str | None:
    match = UNIT_RE.search(text)
    if match is None:
        return None
    return UNIT_NAMES[match[1].lower()]


def _clean(cell: str | None) -> str:
    return " ".join((cell or "").split())
