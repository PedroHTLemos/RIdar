"""Blocos simples de um documento extraído. É o único formato que o resto do pipeline conhece.

Quem produz os blocos é o adaptador do docling (ridar/ingest/extract.py). Os testes
do chunking e do pipeline montam blocos à mão, sem o docling.
"""

import re
from dataclasses import dataclass
from typing import Literal

UNIT_RE = re.compile(r"R\$\s*(bilh(?:ões|oes)|milh(?:ões|oes)|mil)\b|\(em R\$\)", re.IGNORECASE)
QUARTER_RE = re.compile(r"\b([1-4])T\s?(\d{4}|\d{2})\b")
UNIT_NAMES = {
    "mil": "R$ mil",
    "milhões": "R$ milhões",
    "milhoes": "R$ milhões",
    "bilhões": "R$ bilhões",
    "bilhoes": "R$ bilhões",
}


def find_unit(text: str | None) -> str | None:
    """Unidade monetária citada no texto: 'R$ mil', 'R$ milhões', 'R$ bilhões' ou 'R$'."""
    if not text:
        return None
    match = UNIT_RE.search(text)
    if match is None:
        return None
    if match.group(1) is None:
        return "R$"
    return UNIT_NAMES[match.group(1).lower()]


def find_quarter(text: str) -> tuple[int, int] | None:
    """(trimestre, ano) do primeiro trecho 'NT AAAA' ou 'NTAA' encontrado no texto."""
    match = QUARTER_RE.search(text)
    if match is None:
        return None
    year = int(match[2]) if len(match[2]) == 4 else 2000 + int(match[2])
    return int(match[1]), year


@dataclass(frozen=True)
class TextBlock:
    page: int
    section: str | None
    text: str


UnitSource = Literal["table", "above", "page", "document"]
# table: legenda ou cabeçalho da tabela; above: texto logo acima; page: outra declaração na
# mesma página; document: primeira declaração do documento (unit_page diz em qual página).


@dataclass(frozen=True)
class TableBlock:
    page: int
    section: str | None
    index: int  # ordem da tabela na página, base 1
    title: str | None  # legenda da tabela, quando existe
    unit: str | None
    headers: list[str]  # só as colunas de valor; a coluna de rótulo não entra
    rows: list[list[str]]  # linha completa, rótulo na posição 0; valores como estão no PDF
    unit_source: UnitSource | None = None
    unit_page: int | None = None


Block = TextBlock | TableBlock


@dataclass(frozen=True)
class ExtractedDocument:
    page_count: int
    blocks: list[Block]

    def first_page_quarter(self) -> tuple[int, int] | None:
        text = " ".join(b.text for b in self.blocks if isinstance(b, TextBlock) and b.page == 1)
        return find_quarter(text)
