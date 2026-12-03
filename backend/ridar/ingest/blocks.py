"""Blocos simples de um documento extraído. É o único formato que o resto do pipeline conhece.

Quem produz os blocos é o adaptador do docling (ridar/ingest/extract.py). Os testes
do chunking e do pipeline montam blocos à mão, sem o docling.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

# Moeda (R$ ou US$) seguida de escala, ou moeda entre parênteses sem escala: "(em R$)".
UNIT_RE = re.compile(
    r"(R\$|US\$)\s*(bilh(?:ões|oes)|milh(?:ões|oes)|mil)\b|\(em (R\$|US\$)\)", re.IGNORECASE
)
QUARTER_RE = re.compile(r"\b([1-4])T\s?(\d{4}|\d{2})\b")
# "3° Trimestre de 2026", "3º trimestre de 2026" (ordinal numérico, ano com 4 dígitos)
ORDINAL_NUM_QUARTER_RE = re.compile(
    r"\b([1-4])\s*[°º]\s*trimestre(?:\s+de)?\s+(\d{4})\b", re.IGNORECASE
)
# "terceiro trimestre de 2026"
ORDINAL_WORD_QUARTER_RE = re.compile(
    r"\b(primeiro|segundo|terceiro|quarto)\s+trimestre(?:\s+de)?\s+(\d{4})\b", re.IGNORECASE
)
ORDINAL_WORDS = {"primeiro": 1, "segundo": 2, "terceiro": 3, "quarto": 4}
SCALE_NAMES = {
    "mil": "mil",
    "milhões": "milhões",
    "milhoes": "milhões",
    "bilhões": "bilhões",
    "bilhoes": "bilhões",
}


def find_unit(text: str | None) -> str | None:
    """Unidade citada no texto: 'R$ mil', 'R$ milhões', 'R$ bilhões', 'R$', e as mesmas com US$.

    'em US$' sem escala vira 'US$'. Escala nunca é inventada: sem a palavra, não há escala.
    """
    if not text:
        return None
    match = UNIT_RE.search(text)
    if match is None:
        return None
    if match.group(1) is not None:
        return f"{match.group(1).upper()} {SCALE_NAMES[match.group(2).lower()]}"
    return match.group(3).upper()


def find_quarter(text: str) -> tuple[int, int] | None:
    """(trimestre, ano) do primeiro trimestre citado no texto.

    Reconhece '3T26', '3T 2026', '3° Trimestre de 2026', '3º trimestre de 2026' e
    'terceiro trimestre de 2026'. Vale o que aparece primeiro no texto.
    """
    candidates: list[tuple[int, tuple[int, int]]] = []
    if match := QUARTER_RE.search(text):
        year = int(match[2]) if len(match[2]) == 4 else 2000 + int(match[2])
        candidates.append((match.start(), (int(match[1]), year)))
    if match := ORDINAL_NUM_QUARTER_RE.search(text):
        candidates.append((match.start(), (int(match[1]), int(match[2]))))
    if match := ORDINAL_WORD_QUARTER_RE.search(text):
        candidates.append((match.start(), (ORDINAL_WORDS[match[1].lower()], int(match[2]))))
    if not candidates:
        return None
    return min(candidates, key=lambda candidate: candidate[0])[1]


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

    def quarter_in_pages(self, pages: tuple[int, ...]) -> tuple[int, int] | None:
        text = " ".join(b.text for b in self.blocks if isinstance(b, TextBlock) and b.page in pages)
        return find_quarter(text)


def resolve_quarter(
    extracted: ExtractedDocument, page_one_text: Callable[[], str]
) -> tuple[int, int] | None:
    """Trimestre do documento. O primeiro passo que achar um trimestre decide:

    1. texto do docling da página 1;
    2. texto da página 1 pelo outro extrator (page_one_text, pdfplumber);
    3. só se os dois anteriores não acharam nada: texto do docling das páginas 2 e 3.

    O chamador compara o resultado com o catálogo; diferente dele, o documento falha.
    """
    found = extracted.quarter_in_pages((1,))
    if found is not None:
        return found
    found = find_quarter(page_one_text())
    if found is not None:
        return found
    return extracted.quarter_in_pages((2, 3))


def keep_pages(doc: ExtractedDocument, page_range: tuple[int, int] | None) -> ExtractedDocument:
    """Só os blocos do intervalo (base 1, inclusivo). Os números de página não mudam.

    None devolve o documento como está.
    """
    if page_range is None:
        return doc
    first, last = page_range
    kept = [block for block in doc.blocks if first <= block.page <= last]
    return ExtractedDocument(page_count=doc.page_count, blocks=kept)
