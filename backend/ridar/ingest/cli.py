"""CLI da ingestão. Uso: `uv run --group ingest python -m ridar.ingest --ticker WEGE3`."""

import argparse
import sys
from pathlib import Path

from sqlalchemy import select

from ridar.clients.gemini import GeminiClient
from ridar.core.config import BACKEND_DIR, get_settings
from ridar.core.db import get_engine
from ridar.core.logging import configure_logging
from ridar.db.models import Company
from ridar.ingest.catalog import CatalogError, SourceEntry, check_known_tickers, load_catalog
from ridar.ingest.download import local_pdf
from ridar.ingest.embed import EmbeddingService, RateLimiter
from ridar.ingest.pipeline import RunReport, default_downloader, run_ingestion

DEFAULT_CATALOG = BACKEND_DIR / "data" / "sources.yaml"
DEFAULT_DATA_DIR = BACKEND_DIR / "data" / "pdfs"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ridar.ingest")
    parser.add_argument("--ticker", help="ticker a ingerir, ex.: WEGE3 (padrão: todos)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="baixa, extrai e faz chunking, sem gravar no banco nem chamar o Gemini",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="reprocessa mesmo um documento já embedado: apaga e recria os trechos",
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help=(
            "não baixa: usa data/pdfs/<ticker>_<trimestre>.pdf, baixado à mão; "
            "a URL do catálogo continua sendo a origem"
        ),
    )
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    engine = get_engine()

    with engine.connect() as conn:
        known = set(conn.scalars(select(Company.ticker)))
    try:
        entries = load_catalog(args.catalog)
        check_known_tickers(entries, known)
    except CatalogError as exc:
        print(f"Catálogo inválido: {exc}", file=sys.stderr)
        return 2

    if args.ticker:
        wanted = args.ticker.upper()
        entries = [entry for entry in entries if entry.ticker == wanted]
        if not entries:
            print(f"Nenhuma entrada no catálogo para {wanted}", file=sys.stderr)
            return 2

    embedder = None if args.dry_run else _build_embedder()
    report = run_ingestion(
        engine,
        entries,
        data_dir=args.data_dir,
        embedder=embedder,
        downloader=local_pdf if args.local else default_downloader,
        force=args.force,
    )
    print(format_summary(report, entries))
    return 1 if any(doc.status == "failed" for doc in report.documents) else 0


def _build_embedder() -> EmbeddingService:
    settings = get_settings()
    if settings.gemini_api_key is None:
        raise SystemExit("GEMINI_API_KEY não definida (use --dry-run para não chamar o Gemini)")
    client = GeminiClient(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.gemini_embedding_model,
        dimensions=settings.embedding_dimensions,
    )
    limiter = RateLimiter(
        rpm=settings.gemini_rpm,
        tpm=settings.gemini_tpm,
        rpd=settings.gemini_rpd,
        count_mode=settings.gemini_count_mode,
    )
    label = f"{settings.gemini_embedding_model}@{settings.embedding_dimensions}"
    return EmbeddingService(client, limiter, label, batch_size=settings.gemini_batch_size)


def format_summary(report: RunReport, entries: list[SourceEntry]) -> str:
    docs = report.documents
    by_status: dict[str, int] = {}
    for doc in docs:
        by_status[doc.status] = by_status.get(doc.status, 0) + 1
    text_chunks = sum(d.text_chunks for d in docs)
    table_chunks = sum(d.table_chunks for d in docs)
    lines = [
        "Resumo da ingestão",
        f"  Documentos: {len(docs)} de {len(entries)} do catálogo "
        + ", ".join(f"{status}={count}" for status, count in sorted(by_status.items())),
        f"  Páginas: {sum(d.pages for d in docs)}",
        f"  Chunks por tipo: texto={text_chunks} tabela={table_chunks}",
        f"  Chunks embedados nesta execução: {sum(d.embedded for d in docs)}",
        f"  Tempo: {report.elapsed_seconds:.1f} s",
    ]
    for doc in docs:
        detail = (
            f"{doc.status}, {doc.pages} págs, {doc.text_chunks} texto / {doc.table_chunks} tabela"
        )
        if doc.error:
            detail += f" — {doc.error}"
        lines.append(f"  - {doc.ticker} {doc.quarter_label}: {detail}")
    return "\n".join(lines)
