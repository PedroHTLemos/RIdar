"""Busca vetorial com filtro por metadados. O filtro entra no WHERE, antes da ordenação
por similaridade, e o índice HNSW continua a varredura até achar k linhas que passem."""

from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ridar.db.models import Chunk, Document
from ridar.rag.query import QueryFilters


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    ticker: str
    fiscal_year: int
    fiscal_quarter: int
    page: int
    kind: str
    content: str
    source_url: str | None
    similarity: float


def search_chunks(
    session: Session,
    *,
    query_vector: list[float],
    embedding_model: str,
    filters: QueryFilters,
    k: int,
) -> list[Hit]:
    """Deve rodar dentro de uma transação: o SET LOCAL vale só até o commit."""
    session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    distance = Chunk.embedding.cosine_distance(query_vector)
    statement = (
        select(
            Chunk.id,
            Chunk.ticker,
            Chunk.fiscal_year,
            Chunk.fiscal_quarter,
            Chunk.page,
            Chunk.kind,
            Chunk.content,
            Document.source_url,
            distance.label("distance"),
        )
        .join(Document, Chunk.document_id == Document.id)
        .where(Chunk.embedding.is_not(None), Chunk.embedding_model == embedding_model)
    )
    if filters.ticker is not None:
        statement = statement.where(Chunk.ticker == filters.ticker)
    if filters.quarter is not None:
        statement = statement.where(
            Chunk.fiscal_year == filters.quarter.fiscal_year,
            Chunk.fiscal_quarter == filters.quarter.fiscal_quarter,
        )
    rows = session.execute(statement.order_by(distance).limit(k)).all()
    return [
        Hit(
            chunk_id=row.id,
            ticker=row.ticker,
            fiscal_year=row.fiscal_year,
            fiscal_quarter=row.fiscal_quarter,
            page=row.page,
            kind=row.kind,
            content=row.content,
            source_url=row.source_url,
            similarity=1.0 - float(row.distance),
        )
        for row in rows
    ]
