"""Chunking de blocos em trechos com metadados (ticker, ano, trimestre, página, tipo).

Estimativa de tokens: 1 token ≈ 4 caracteres, arredondado para cima. É uma aproximação
para dimensionar trechos e lotes. Não é a contagem exata do tokenizer do Gemini.

Regras:
- Texto: blocos seguidos da mesma página e da mesma seção formam um trecho contínuo, com
  janelas de até MAX_TOKENS e OVERLAP_TOKENS de sobreposição. O trecho começa com
  "Seção: <título>" para dar contexto. Texto nunca cruza página.
- Tabela que cabe inteira em MAX_TOKENS vira um único trecho e nunca é cortada.
- Tabela maior é dividida por linhas. Cada trecho repete o cabeçalho: seção, título,
  unidade e colunas. Não há sobreposição de linhas entre trechos de tabela.
- Uma linha isolada maior que MAX_TOKENS fica em trecho próprio, acima do limite.
- Linha de tabela: "rótulo | coluna1: valor | coluna2: valor". Valores não são convertidos.
"""

import math
import re
from dataclasses import dataclass
from typing import Literal

from ridar.ingest.blocks import ExtractedDocument, TableBlock, TextBlock

MAX_TOKENS = 500
OVERLAP_TOKENS = 50

ChunkKind = Literal["text", "table"]


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


@dataclass(frozen=True)
class ChunkRecord:
    ticker: str
    fiscal_year: int
    fiscal_quarter: int
    page: int
    kind: ChunkKind
    chunk_index: int
    content: str
    token_count: int


def split_text(text: str, max_tokens: int = MAX_TOKENS, overlap: int = OVERLAP_TOKENS) -> list[str]:
    """Divide texto em trechos de até max_tokens, com sobreposição de até overlap tokens."""
    if overlap >= max_tokens:
        raise ValueError("overlap deve ser menor que max_tokens")
    chunks: list[str] = []
    current: list[str] = []
    for word in text.split():
        if current and estimate_tokens(" ".join([*current, word])) > max_tokens:
            chunks.append(" ".join(current))
            current = _tail_within(current, overlap)
            if current and estimate_tokens(" ".join([*current, word])) > max_tokens:
                # A sobreposição sozinha com a palavra estoura o limite: não repete nada.
                current = []
        current.append(word)
    if current:
        chunks.append(" ".join(current))
    return chunks


def _tail_within(words: list[str], budget: int) -> list[str]:
    tail: list[str] = []
    for word in reversed(words):
        if estimate_tokens(" ".join([word, *tail])) > budget:
            break
        tail.insert(0, word)
    return tail


def table_header_lines(table: TableBlock) -> list[str]:
    lines: list[str] = []
    if table.section:
        lines.append(f"Seção: {table.section}")
    lines.append(f"Tabela {table.index} da página {table.page}: {table.title or 'sem título'}")
    if table.unit:
        lines.append(f"Unidade: {table.unit}{_unit_origin(table)}")
    lines.append("Colunas: " + " | ".join(table.headers))
    return lines


def _unit_origin(table: TableBlock) -> str:
    if table.unit_source == "table":
        return " (declarada na tabela)"
    if table.unit_source == "above":
        return f" (texto acima da tabela, página {table.unit_page})"
    if table.unit_source == "page":
        return f" (declarada na página {table.unit_page})"
    if table.unit_source == "document":
        return f" (declarada na página {table.unit_page}, primeira do documento)"
    return ""


_ROW_DOLLAR_RE = re.compile(r"\bem US\$", re.IGNORECASE)


def row_unit(label: str, table_unit: str | None) -> str | None:
    """Unidade de uma linha cujo rótulo diz 'em US$': a mesma escala da tabela, em dólares.

    Tabela em 'R$ mil' e linha 'Mercado Externo em US$' -> 'US$ mil'. Tabela sem escala -> 'US$'.
    Rótulos sem 'em US$' não mudam.
    """
    if not table_unit or not _ROW_DOLLAR_RE.search(label):
        return None
    parts = table_unit.split(" ", 1)
    return f"US$ {parts[1]}" if len(parts) == 2 else "US$"


def table_row_lines(table: TableBlock) -> list[str]:
    """Uma linha de texto por linha da tabela: 'rótulo | coluna: valor | ...'."""
    lines: list[str] = []
    for row in table.rows:
        label = row[0] if row and row[0] else "sem rótulo"
        currency = row_unit(label, table.unit)
        if currency:
            label = f"{label} ({currency})"
        pairs = [
            f" | {table.headers[position - 1]}: {value}"
            for position, value in enumerate(row[1:], start=1)
            if value and position - 1 < len(table.headers)
        ]
        lines.append(label + "".join(pairs))
    return lines


def table_chunks(table: TableBlock, max_tokens: int = MAX_TOKENS) -> list[str]:
    header = "\n".join(table_header_lines(table))
    rows = table_row_lines(table)
    whole = "\n".join([header, *rows])
    if estimate_tokens(whole) <= max_tokens:
        return [whole]

    pieces: list[str] = []
    current: list[str] = []
    for line in rows:
        candidate = "\n".join([header, *current, line])
        if current and estimate_tokens(candidate) > max_tokens:
            pieces.append("\n".join([header, *current]))
            current = []
        current.append(line)
    if current:
        pieces.append("\n".join([header, *current]))
    return pieces


def build_chunks(
    document: ExtractedDocument,
    *,
    ticker: str,
    fiscal_year: int,
    fiscal_quarter: int,
    max_tokens: int = MAX_TOKENS,
    overlap: int = OVERLAP_TOKENS,
) -> list[ChunkRecord]:
    records: list[ChunkRecord] = []

    def emit(kind: ChunkKind, page: int, content: str) -> None:
        records.append(
            ChunkRecord(
                ticker=ticker,
                fiscal_year=fiscal_year,
                fiscal_quarter=fiscal_quarter,
                page=page,
                kind=kind,
                chunk_index=len(records),
                content=content,
                token_count=estimate_tokens(content),
            )
        )

    for unit in _units(document):
        if isinstance(unit, TableBlock):
            for content in table_chunks(unit, max_tokens):
                emit("table", unit.page, content)
            continue
        page, section, texts = unit
        prefix = f"Seção: {section}\n" if section else ""
        budget = max(max_tokens - estimate_tokens(prefix), max_tokens // 2)
        for piece in split_text(" ".join(texts), budget, overlap):
            emit("text", page, prefix + piece)
    return records


def _units(document: ExtractedDocument) -> list[TableBlock | tuple[int, str | None, list[str]]]:
    """Agrupa blocos em unidades: tabelas inteiras, ou corridas de texto da mesma página/seção."""
    units: list[TableBlock | tuple[int, str | None, list[str]]] = []
    run: tuple[int, str | None, list[str]] | None = None
    for block in document.blocks:
        if isinstance(block, TableBlock):
            if run is not None:
                units.append(run)
                run = None
            units.append(block)
            continue
        assert isinstance(block, TextBlock)
        if run is not None and (run[0], run[1]) == (block.page, block.section):
            run[2].append(block.text)
        else:
            if run is not None:
                units.append(run)
            run = (block.page, block.section, [block.text])
    if run is not None:
        units.append(run)
    return units
