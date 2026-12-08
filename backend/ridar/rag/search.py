"""Busca de trechos: vetorial (HNSW) e, opcionalmente, híbrida (vetorial + full-text do Postgres).

O filtro de ticker e de trimestre entra no WHERE, antes da ordenação, nas duas buscas. O índice
HNSW continua a varredura até achar k linhas que passem (ver search_chunks).

Modo híbrido: as duas listas (vetorial e full-text) são cortadas no pool e fundidas por RRF.
A recusa por limiar NÃO muda: ela usa só a similaridade vetorial do 1º trecho (Busca.similaridade
_topo), mesmo quando a fusão põe outro trecho na frente. O híbrido muda a ordem e quais trechos
vão ao modelo, nunca a decisão de recusar.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import ColumnElement, Row, Select, func, literal_column, select, text
from sqlalchemy.orm import Session

from ridar.db.models import Chunk, Document
from ridar.rag.fts import montar_consulta
from ridar.rag.fusion import fundir_rrf
from ridar.rag.query import NomeEmpresa, QueryFilters

Modo = Literal["vetorial", "hibrida"]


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


@dataclass(frozen=True)
class ConfigBusca:
    """Padrão vetorial: o híbrido só roda com SEARCH_MODE=hibrida."""

    modo: Modo = "vetorial"
    # Candidatos por lista antes da fusão. Com pool >= k, cada lista tem candidatos para o top-k;
    # com pool menor, a união das duas listas tem no máximo 2 x pool itens.
    pool: int = 40
    k_rrf: int = 60  # constante do RRF: 1 / (k_rrf + posição)


@dataclass(frozen=True)
class Busca:
    hits: list[Hit]  # ordem final: fusão RRF no modo híbrido, similaridade no vetorial
    # Similaridade vetorial do 1º trecho da busca vetorial. É o valor que o limiar compara,
    # em qualquer modo. None se a busca vetorial não achou nada.
    similaridade_topo: float | None


def _selecionar(
    query_vector: list[float],
    embedding_model: str,
    filters: QueryFilters,
) -> tuple[Select[Any], ColumnElement[Any]]:
    """SELECT das colunas do Hit e da distância cosseno, com filtros de modelo, ticker e trimestre.

    Devolve (statement, distância). Quem chama acrescenta ORDER BY e LIMIT.
    """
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
    return statement, distance


def _hits(rows: Sequence[Row[Any]]) -> list[Hit]:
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
    statement, distance = _selecionar(query_vector, embedding_model, filters)
    rows = session.execute(statement.order_by(distance).limit(k)).all()
    return _hits(rows)


def search_chunks_fts(
    session: Session,
    *,
    query_vector: list[float],
    embedding_model: str,
    consulta: str,
    filters: QueryFilters,
    k: int,
) -> list[Hit]:
    """Full-text com ranking ts_rank_cd. `consulta` vem de montar_consulta (OR de lexemas).

    Consulta vazia devolve lista vazia. A distância vetorial vai junto, para o Hit sair com a
    mesma similaridade que teria na busca vetorial.
    """
    if not consulta:
        return []
    tsquery = func.to_tsquery(literal_column("'portuguese'::regconfig"), consulta)
    statement, distance = _selecionar(query_vector, embedding_model, filters)
    statement = statement.where(Chunk.busca_tsv.op("@@")(tsquery))
    rank = func.ts_rank_cd(Chunk.busca_tsv, tsquery)
    rows = session.execute(statement.order_by(rank.desc(), Chunk.id).limit(k)).all()
    return _hits(rows)


def buscar_trechos(
    session: Session,
    *,
    query_vector: list[float],
    pergunta: str,
    nomes: tuple[NomeEmpresa, ...],
    embedding_model: str,
    filters: QueryFilters,
    k: int,
    config: ConfigBusca,
) -> Busca:
    """Trechos para o /ask. Deve rodar dentro de uma transação (ver search_chunks)."""
    if config.modo == "vetorial":
        hits = search_chunks(
            session,
            query_vector=query_vector,
            embedding_model=embedding_model,
            filters=filters,
            k=k,
        )
        return Busca(hits=hits, similaridade_topo=hits[0].similarity if hits else None)

    pool = config.pool
    vetoriais = search_chunks(
        session,
        query_vector=query_vector,
        embedding_model=embedding_model,
        filters=filters,
        k=pool,
    )
    textuais = search_chunks_fts(
        session,
        query_vector=query_vector,
        embedding_model=embedding_model,
        consulta=montar_consulta(pergunta, nomes=nomes),
        filters=filters,
        k=pool,
    )
    por_id = {h.chunk_id: h for h in [*vetoriais, *textuais]}
    ordem = fundir_rrf(
        [[h.chunk_id for h in vetoriais], [h.chunk_id for h in textuais]],
        k_rrf=config.k_rrf,
        pool=pool,
        limite=k,
    )
    return Busca(
        hits=[por_id[i] for i in ordem],
        similaridade_topo=vetoriais[0].similarity if vetoriais else None,
    )
