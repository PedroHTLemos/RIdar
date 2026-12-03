"""Orquestra a ingestão: download, extração, checagem do trimestre, chunking,
persistência e embeddings. Um documento com falha não interrompe os outros."""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import structlog
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.orm import Session

from ridar.db.models import Chunk, Document
from ridar.ingest.blocks import ExtractedDocument, resolve_quarter
from ridar.ingest.catalog import SourceEntry
from ridar.ingest.chunking import ChunkRecord, build_chunks
from ridar.ingest.download import DownloadError, DownloadResult, IngestError, download_pdf
from ridar.ingest.embed import DailyQuotaExhausted, EmbeddingService
from ridar.ingest.extract import (
    ExtractionError,
    extract_document,
    extractor_label,
    page_one_text_with_pdfplumber,
)

log = structlog.get_logger(__name__)

Downloader = Callable[[SourceEntry, Path], DownloadResult]
Extractor = Callable[[Path, tuple[int, int] | None], ExtractedDocument]


def default_downloader(entry: SourceEntry, data_dir: Path) -> DownloadResult:
    return download_pdf(entry, data_dir)


@dataclass
class DocumentReport:
    ticker: str
    quarter_label: str
    status: str = "pending"  # embedded | skipped | failed | dry-run | partial
    pages: int = 0
    text_chunks: int = 0
    table_chunks: int = 0
    embedded: int = 0
    error: str | None = None


@dataclass
class RunReport:
    documents: list[DocumentReport] = field(default_factory=list)
    started_at: float = field(default_factory=time.monotonic)
    elapsed_seconds: float = 0.0

    def finish(self) -> None:
        self.elapsed_seconds = time.monotonic() - self.started_at


def run_ingestion(
    engine: Engine,
    entries: Sequence[SourceEntry],
    *,
    data_dir: Path,
    embedder: EmbeddingService | None,
    downloader: Downloader = default_downloader,
    extract: Extractor = extract_document,
    force: bool = False,
) -> RunReport:
    """Processa as entradas em ordem. embedder=None equivale ao modo dry-run.

    force=True reprocessa mesmo um documento já embedado com o mesmo sha256.
    Sem force, um documento extraído por outro extrator também é reprocessado.
    """
    report = RunReport()
    dry_run = embedder is None
    for entry in entries:
        doc = _process(engine, entry, data_dir, embedder, downloader, extract, force, dry_run)
        report.documents.append(doc)
        if doc.status == "partial":
            break  # cota diária esgotada: as próximas entradas ficam para outra execução
    report.finish()
    return report


def _process(
    engine: Engine,
    entry: SourceEntry,
    data_dir: Path,
    embedder: EmbeddingService | None,
    downloader: Downloader,
    extract: Extractor,
    force: bool,
    dry_run: bool,
) -> DocumentReport:
    doc = DocumentReport(ticker=entry.ticker, quarter_label=entry.quarter_label)
    try:
        download = downloader(entry, data_dir)
        if embedder is not None and not force:
            resumed_id = _resumable_document_id(engine, entry, download.sha256)
            if resumed_id is not None:
                return _resume_embedding(engine, entry, doc, resumed_id, embedder)
        extracted = extract(download.path, entry.page_range)
        quarter = resolve_quarter(extracted, lambda: page_one_text_with_pdfplumber(download.path))
    except (DownloadError, ExtractionError) as exc:
        return _fail(engine, entry, doc, str(exc), dry_run)

    doc.pages = extracted.page_count
    if entry.last_page is not None and entry.last_page > extracted.page_count:
        return _fail(
            engine,
            entry,
            doc,
            f"last_page ({entry.last_page}) passa do número de páginas do PDF "
            f"({extracted.page_count})",
            dry_run,
        )
    if quarter != (entry.fiscal_quarter, entry.fiscal_year):
        found = f"{quarter[0]}T{quarter[1]}" if quarter else "não encontrado"
        return _fail(
            engine,
            entry,
            doc,
            f"trimestre encontrado no documento ({found}) não bate com o catálogo "
            f"({entry.quarter_label})",
            dry_run,
        )

    chunks = build_chunks(
        extracted,
        ticker=entry.ticker,
        fiscal_year=entry.fiscal_year,
        fiscal_quarter=entry.fiscal_quarter,
    )
    doc.text_chunks = sum(1 for c in chunks if c.kind == "text")
    doc.table_chunks = sum(1 for c in chunks if c.kind == "table")

    if dry_run:
        doc.status = "dry-run"
        return doc
    assert embedder is not None
    return _persist_and_embed(engine, entry, doc, download, extracted, chunks, embedder, force)


def _resumable_document_id(engine: Engine, entry: SourceEntry, sha256: str) -> int | None:
    """Documento com o mesmo PDF e extrator, com chunks gravados e status extracted ou failed.

    A retomada embeda só os chunks pendentes: não reextrai o PDF nem repete as checagens,
    que já passaram na primeira vez (chunks só são gravados depois delas).
    """
    extractor = extractor_label(entry.page_range)
    with Session(engine) as session:
        existing = _find_document(session, entry)
        if (
            existing is None
            or existing.sha256 != sha256
            or existing.extractor != extractor
            or existing.status not in ("extracted", "failed")
        ):
            return None
        stored = (
            session.scalar(
                select(func.count()).select_from(Chunk).where(Chunk.document_id == existing.id)
            )
            or 0
        )
        return existing.id if stored > 0 else None


def _resume_embedding(
    engine: Engine,
    entry: SourceEntry,
    doc: DocumentReport,
    document_id: int,
    embedder: EmbeddingService,
) -> DocumentReport:
    with Session(engine) as session:
        document = session.get(Document, document_id)
        doc.pages = (document.page_count or 0) if document is not None else 0
        kinds = dict(
            session.execute(
                select(Chunk.kind, func.count())
                .where(Chunk.document_id == document_id)
                .group_by(Chunk.kind)
            ).all()
        )
    doc.text_chunks = int(kinds.get("text", 0))
    doc.table_chunks = int(kinds.get("table", 0))
    log.info("document_resumed", ticker=entry.ticker, label=entry.quarter_label)
    return _embed_stored(engine, entry, doc, document_id, embedder)


def _persist_and_embed(
    engine: Engine,
    entry: SourceEntry,
    doc: DocumentReport,
    download: DownloadResult,
    extracted: ExtractedDocument,
    chunks: list[ChunkRecord],
    embedder: EmbeddingService,
    force: bool,
) -> DocumentReport:
    extractor = extractor_label(entry.page_range)
    with Session(engine) as session:
        existing = _find_document(session, entry)
        existing_id = existing.id if existing is not None else None
        existing_status = existing.status if existing is not None else None
        same_pdf = existing is not None and existing.sha256 == download.sha256
        same_extractor = existing is not None and existing.extractor == extractor
        if same_pdf and same_extractor and existing_status == "embedded" and not force:
            doc.status = "skipped"
            log.info("document_skipped", ticker=entry.ticker, label=entry.quarter_label)
            return doc
        stored_chunks = 0
        if same_pdf and existing_id is not None:
            stored_chunks = (
                session.scalar(
                    select(func.count()).select_from(Chunk).where(Chunk.document_id == existing_id)
                )
                or 0
            )
        other_owner = session.scalar(
            select(Document.id).where(
                Document.sha256 == download.sha256,
                Document.id != (existing_id if existing_id is not None else -1),
            )
        )
    if other_owner is not None:
        return _fail(engine, entry, doc, "PDF idêntico a outro documento já ingerido", False)

    # Mesmo PDF já extraído (ou com falha depois dos chunks): retoma só os embeddings pendentes.
    resumable = (
        not force
        and same_pdf
        and same_extractor
        and stored_chunks > 0
        and existing_status in ("extracted", "failed")
    )
    if resumable and existing_id is not None:
        document_id = existing_id
    else:
        document_id = _store(engine, entry, download, extracted.page_count, chunks, extractor)

    return _embed_stored(engine, entry, doc, document_id, embedder)


def _embed_stored(
    engine: Engine,
    entry: SourceEntry,
    doc: DocumentReport,
    document_id: int,
    embedder: EmbeddingService,
) -> DocumentReport:
    try:
        doc.embedded = embedder.embed_pending(engine, document_id)
    except DailyQuotaExhausted as exc:
        doc.status = "partial"
        doc.error = str(exc)
        _set_status(engine, document_id, "extracted", doc.error)
        return doc
    except IngestError as exc:
        doc.status = "failed"
        doc.error = str(exc)
        _set_status(engine, document_id, "failed", doc.error)
        return doc
    except Exception as exc:  # erro de rede/API já esgotou o retry; registra e segue
        doc.status = "failed"
        doc.error = f"embedding: {type(exc).__name__}"
        _set_status(engine, document_id, "failed", doc.error)
        log.warning("embedding_failed", ticker=entry.ticker, error=doc.error)
        return doc

    with Session(engine) as session:
        pending = session.scalar(
            select(func.count())
            .select_from(Chunk)
            .where(Chunk.document_id == document_id, Chunk.embedding.is_(None))
        )
    if pending:
        doc.status = "partial"
        doc.error = f"{pending} chunk(s) sem embedding"
        _set_status(engine, document_id, "extracted", doc.error)
    else:
        doc.status = "embedded"
        _set_status(engine, document_id, "embedded", None)
    return doc


def _store(
    engine: Engine,
    entry: SourceEntry,
    download: DownloadResult,
    page_count: int,
    chunks: list[ChunkRecord],
    extractor: str,
) -> int:
    """Cria ou atualiza o documento e recria os chunks numa única transação."""
    with Session(engine) as session, session.begin():
        document = _find_document(session, entry)
        if document is None:
            document = Document(
                ticker=entry.ticker,
                quarter_label=entry.quarter_label,
                fiscal_year=entry.fiscal_year,
                fiscal_quarter=entry.fiscal_quarter,
            )
            session.add(document)
        else:
            session.execute(delete(Chunk).where(Chunk.document_id == document.id))
        document.quarter_label = entry.quarter_label
        document.published_at = entry.published_at
        document.source_url = entry.source_url
        document.sha256 = download.sha256
        document.extractor = extractor
        document.page_count = page_count
        document.status = "extracted"
        document.error = None
        document.ingested_at = datetime.now(UTC)
        session.flush()
        session.add_all(
            Chunk(
                document_id=document.id,
                ticker=chunk.ticker,
                fiscal_year=chunk.fiscal_year,
                fiscal_quarter=chunk.fiscal_quarter,
                page=chunk.page,
                kind=chunk.kind,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                token_count=chunk.token_count,
            )
            for chunk in chunks
        )
        return int(document.id)


def _fail(
    engine: Engine,
    entry: SourceEntry,
    doc: DocumentReport,
    message: str,
    dry_run: bool,
) -> DocumentReport:
    doc.status = "failed"
    doc.error = message
    log.warning("document_failed", ticker=entry.ticker, label=entry.quarter_label, error=message)
    if not dry_run:
        _upsert_failed(engine, entry, message)
    return doc


def _upsert_failed(engine: Engine, entry: SourceEntry, message: str) -> None:
    with Session(engine) as session, session.begin():
        document = _find_document(session, entry)
        if document is not None and document.status == "embedded":
            # Documento já completo não é rebaixado por uma falha de download nesta execução.
            return
        if document is None:
            session.add(
                Document(
                    ticker=entry.ticker,
                    quarter_label=entry.quarter_label,
                    fiscal_year=entry.fiscal_year,
                    fiscal_quarter=entry.fiscal_quarter,
                    published_at=entry.published_at,
                    source_url=entry.source_url,
                    status="failed",
                    error=message,
                )
            )
        else:
            document.status = "failed"
            document.error = message


def _set_status(engine: Engine, document_id: int, status: str, error: str | None) -> None:
    with Session(engine) as session, session.begin():
        session.execute(
            update(Document)
            .where(Document.id == document_id)
            .values(status=status, error=error, ingested_at=datetime.now(UTC))
        )


def _find_document(session: Session, entry: SourceEntry) -> Document | None:
    return (
        session.execute(
            select(Document).where(
                Document.ticker == entry.ticker,
                Document.fiscal_year == entry.fiscal_year,
                Document.fiscal_quarter == entry.fiscal_quarter,
            )
        )
        .scalars()
        .first()
    )
