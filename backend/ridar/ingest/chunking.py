"""Chunking de texto e de tabelas.

Estimativa de tokens: 1 token ≈ 4 caracteres, arredondado para cima. É uma aproximação
para dimensionar trechos e lotes. Não é a contagem exata do tokenizer do Gemini.

Regras:
- Texto: janelas de até MAX_TOKENS, com OVERLAP_TOKENS de sobreposição entre trechos
  consecutivos da mesma página. Trechos nunca cruzam páginas.
- Tabela que cabe inteira em MAX_TOKENS vira um único trecho e nunca é cortada.
- Tabela maior é dividida por linhas. Cada trecho repete o cabeçalho (título, unidade
  e colunas). Não há sobreposição de linhas entre trechos de tabela.
- Uma linha isolada maior que MAX_TOKENS fica em trecho próprio, acima do limite.
"""

import math
from dataclasses import dataclass
from typing import Literal

from ridar.ingest.extract import ExtractedDocument, ExtractedTable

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
    """Divide texto em trechos de até max_tokens com sobreposição de até overlap tokens."""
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


def table_header_lines(table: ExtractedTable) -> list[str]:
    columns = [
        name if name else f"coluna {position}"
        for position, name in enumerate(table.header, start=1)
    ]
    title = f"Tabela {table.index} da página {table.page}."
    if table.unit:
        title += f" Unidade: {table.unit}."
    return [title, "Colunas: " + " | ".join(columns)]


def table_row_lines(table: ExtractedTable) -> list[str]:
    """Uma linha de texto por linha da tabela: 'Linha n (rótulo): coluna = valor; ...'."""
    names = [
        name if name else f"coluna {position}"
        for position, name in enumerate(table.header, start=1)
    ]
    lines: list[str] = []
    for number, row in enumerate(table.rows, start=1):
        label = row[0] if row and row[0] else "sem rótulo"
        pairs = [
            f"{names[i]} = {value}"
            for i, value in enumerate(row[1:], start=1)
            if value and i < len(names)
        ]
        line = f"Linha {number} ({label})"
        lines.append(f"{line}: " + "; ".join(pairs) if pairs else line)
    return lines


def table_chunks(table: ExtractedTable, max_tokens: int = MAX_TOKENS) -> list[str]:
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
    for page in document.pages:
        pieces: list[tuple[ChunkKind, str]] = [
            ("text", content) for content in split_text(page.text, max_tokens, overlap)
        ]
        for table in page.tables:
            pieces.extend(("table", content) for content in table_chunks(table, max_tokens))
        for kind, content in pieces:
            records.append(
                ChunkRecord(
                    ticker=ticker,
                    fiscal_year=fiscal_year,
                    fiscal_quarter=fiscal_quarter,
                    page=page.number,
                    kind=kind,
                    chunk_index=len(records),
                    content=content,
                    token_count=estimate_tokens(content),
                )
            )
    return records
