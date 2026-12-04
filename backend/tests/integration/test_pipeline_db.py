"""Testes do pipeline contra um Postgres real (pgvector). Sem rede: download e Gemini são falsos.

Rodam só com RIDAR_TEST_PG_HOST definido. O banco precisa ter nome terminado em _test,
porque o schema public é recriado no início de cada teste.
Variáveis: RIDAR_TEST_PG_HOST, RIDAR_TEST_PG_PORT (5432), RIDAR_TEST_PG_USER (ridar),
RIDAR_TEST_PG_PASSWORD (opcional), RIDAR_TEST_PG_DB (ridar_test).
"""

import hashlib
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session
from tenacity import wait_none

from ridar.db.models import Chunk, Document
from ridar.ingest import pipeline
from ridar.ingest.blocks import ExtractedDocument, TableBlock, TextBlock, keep_pages
from ridar.ingest.catalog import SourceEntry
from ridar.ingest.download import DownloadError, DownloadResult, pdf_path_for
from ridar.ingest.embed import EmbeddingService, RateLimiter
from ridar.ingest.extract import EXTRACTOR_NAME
from ridar.ingest.pipeline import RunReport, run_ingestion

MODEL_LABEL = "gemini-embedding-001@1536"


def fake_extract(path: Path) -> ExtractedDocument:
    """Extrator falso: o 'PDF' de teste é o texto 'NT|nota', sem docling."""
    quarter_word, note = path.read_text().split("|", 1)
    return ExtractedDocument(
        page_count=2,
        blocks=[
            TextBlock(page=1, section=None, text=f"RELEASE DE RESULTADOS {quarter_word} 2026"),
            TextBlock(page=1, section="Mensagem", text=note),
            TableBlock(
                page=2,
                section="Desempenho",
                index=1,
                title="Resultado consolidado",
                unit="R$ milhões",
                headers=["Indicador", "2T26", "1T26"],
                rows=[["Receita liquida", "10143,6", "9470,0"]],
            ),
        ],
    )


def paged_fake_extract(path: Path, page_range: tuple[int, int] | None = None) -> ExtractedDocument:
    """Como extract_document: aplica o intervalo de páginas sobre o extrator falso."""
    return keep_pages(fake_extract(path), page_range)


class FakeDownloader:
    def __init__(self, pdfs: dict[str, bytes], failing: frozenset[str] = frozenset()) -> None:
        self.pdfs = pdfs
        self.failing = failing

    def __call__(self, entry: SourceEntry, data_dir: Path) -> DownloadResult:
        if entry.quarter_label in self.failing:
            raise DownloadError(f"{entry.ticker} {entry.quarter_label}: falha simulada")
        body = self.pdfs[entry.quarter_label]
        dest = pdf_path_for(entry, data_dir)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        return DownloadResult(dest, hashlib.sha256(body).hexdigest(), len(body))


class FakeEmbeddingClient:
    def __init__(self) -> None:
        self.batch_sizes: list[int] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.batch_sizes.append(len(texts))
        return [[1.0] + [0.0] * 1535 for _ in texts]


def _service(client: FakeEmbeddingClient) -> EmbeddingService:
    limiter = RateLimiter(rpm=10_000, tpm=10**9, rpd=10**6, sleep=lambda _: None)
    return EmbeddingService(client, limiter, MODEL_LABEL, wait=wait_none())


def _entry(label: str, quarter: int, published: date) -> SourceEntry:
    return SourceEntry(
        ticker="WEGE3",
        fiscal_year=2026,
        fiscal_quarter=quarter,
        quarter_label=label,
        published_at=published,
        source_url=f"https://files.example.invalid/weg-{label.lower()}.pdf",
    )


def _pdf(quarter_word: str, note: str = "receita estavel") -> bytes:
    return f"{quarter_word}|{note}".encode()


def _run(
    engine: Engine,
    entries: list[SourceEntry],
    tmp_path: Path,
    downloader: FakeDownloader,
    client: FakeEmbeddingClient,
    *,
    force: bool = False,
) -> RunReport:
    return run_ingestion(
        engine,
        entries,
        data_dir=tmp_path,
        embedder=_service(client),
        downloader=downloader,
        extract=paged_fake_extract,
        force=force,
    )


def _chunk_count(engine: Engine) -> int:
    with Session(engine) as session:
        return int(session.scalar(select(func.count()).select_from(Chunk)) or 0)


def _pending_count(engine: Engine) -> int:
    with Session(engine) as session:
        return int(
            session.scalar(select(func.count()).select_from(Chunk).where(Chunk.embedding.is_(None)))
            or 0
        )


def _document(engine: Engine, quarter: int) -> Document:
    with Session(engine) as session:
        doc = session.scalars(
            select(Document).where(Document.fiscal_year == 2026, Document.fiscal_quarter == quarter)
        ).one()
        session.expunge(doc)
        return doc


def test_first_run_embeds_and_second_run_skips(engine: Engine, tmp_path: Path) -> None:
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"2T26": _pdf("2T")})
    entries = [_entry("2T26", 2, date(2026, 7, 22))]

    first = _run(engine, entries, tmp_path, downloader, client)
    chunks = _chunk_count(engine)
    calls = len(client.batch_sizes)

    assert first.documents[0].status == "embedded"
    assert chunks > 0
    assert first.documents[0].embedded == chunks
    assert _pending_count(engine) == 0
    assert _document(engine, 2).status == "embedded"

    second = _run(engine, entries, tmp_path, downloader, client)

    assert second.documents[0].status == "skipped"
    assert _chunk_count(engine) == chunks
    assert len(client.batch_sizes) == calls


def test_changed_pdf_recreates_chunks(engine: Engine, tmp_path: Path) -> None:
    client = FakeEmbeddingClient()
    entries = [_entry("2T26", 2, date(2026, 7, 22))]
    _run(engine, entries, tmp_path, FakeDownloader({"2T26": _pdf("2T", "versao um")}), client)

    report = _run(
        engine, entries, tmp_path, FakeDownloader({"2T26": _pdf("2T", "versao dois")}), client
    )

    assert report.documents[0].status == "embedded"
    with Session(engine) as session:
        contents = session.scalars(select(Chunk.content)).all()
    assert any("versao dois" in c for c in contents)
    assert not any("versao um" in c for c in contents)
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Document)) == 1


def test_resume_embeds_only_pending_chunks(engine: Engine, tmp_path: Path) -> None:
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"2T26": _pdf("2T")})
    entries = [_entry("2T26", 2, date(2026, 7, 22))]
    _run(engine, entries, tmp_path, downloader, client)
    total = _chunk_count(engine)

    # Simula uma execução interrompida: metade dos chunks sem embedding.
    with Session(engine) as session, session.begin():
        session.execute(update(Chunk).where(Chunk.id % 2 == 0).values(embedding=None))
        document = session.scalars(select(Document)).one()
        document.status = "extracted"
    pending = _pending_count(engine)
    before = sum(client.batch_sizes)

    report = _run(engine, entries, tmp_path, downloader, client)

    assert report.documents[0].status == "embedded"
    assert pending > 0 and pending < total
    assert sum(client.batch_sizes) - before == pending
    assert _pending_count(engine) == 0


def test_failed_download_does_not_stop_other_documents(engine: Engine, tmp_path: Path) -> None:
    client = FakeEmbeddingClient()
    downloader = FakeDownloader(
        {"2T26": _pdf("2T"), "3T26": _pdf("3T")}, failing=frozenset({"2T26"})
    )
    entries = [_entry("2T26", 2, date(2026, 7, 22)), _entry("3T26", 3, date(2026, 10, 21))]

    report = _run(engine, entries, tmp_path, downloader, client)

    assert [d.status for d in report.documents] == ["failed", "embedded"]
    failed = _document(engine, 2)
    assert failed.status == "failed"
    assert failed.error is not None and "falha simulada" in failed.error
    assert _document(engine, 3).status == "embedded"


def test_quarter_mismatch_fails_the_document(engine: Engine, tmp_path: Path) -> None:
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"3T26": _pdf("2T")})  # PDF do 2T servido no lugar do 3T
    entries = [_entry("3T26", 3, date(2026, 10, 21))]

    report = _run(engine, entries, tmp_path, downloader, client)

    assert report.documents[0].status == "failed"
    assert report.documents[0].error is not None
    assert "não bate" in report.documents[0].error
    assert _chunk_count(engine) == 0
    assert client.batch_sizes == []


def test_force_reprocesses_an_embedded_document(engine: Engine, tmp_path: Path) -> None:
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"2T26": _pdf("2T")})
    entries = [_entry("2T26", 2, date(2026, 7, 22))]
    _run(engine, entries, tmp_path, downloader, client)
    chunks = _chunk_count(engine)
    calls = len(client.batch_sizes)
    with Session(engine) as session:
        old_ids = set(session.scalars(select(Chunk.id)).all())

    report = _run(engine, entries, tmp_path, downloader, client, force=True)

    assert report.documents[0].status == "embedded"
    assert report.documents[0].embedded == chunks
    assert len(client.batch_sizes) > calls
    assert _chunk_count(engine) == chunks
    with Session(engine) as session:
        new_ids = set(session.scalars(select(Chunk.id)).all())
    assert new_ids.isdisjoint(old_ids)


def test_document_from_another_extractor_is_reprocessed_without_force(
    engine: Engine, tmp_path: Path
) -> None:
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"2T26": _pdf("2T")})
    entries = [_entry("2T26", 2, date(2026, 7, 22))]
    _run(engine, entries, tmp_path, downloader, client)
    with Session(engine) as session, session.begin():
        document = session.scalars(select(Document)).one()
        document.extractor = "docling-0.0.0"
    calls = len(client.batch_sizes)

    report = _run(engine, entries, tmp_path, downloader, client)

    assert report.documents[0].status == "embedded"
    assert len(client.batch_sizes) > calls
    assert _document(engine, 2).extractor == EXTRACTOR_NAME


def test_same_pdf_and_extractor_without_force_is_skipped(engine: Engine, tmp_path: Path) -> None:
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"2T26": _pdf("2T")})
    entries = [_entry("2T26", 2, date(2026, 7, 22))]
    _run(engine, entries, tmp_path, downloader, client)
    calls = len(client.batch_sizes)

    report = _run(engine, entries, tmp_path, downloader, client)

    assert report.documents[0].status == "skipped"
    assert len(client.batch_sizes) == calls


def _cover_missing_extract(path: Path) -> ExtractedDocument:
    """Docling que não leu nenhum texto das páginas 1 a 3 (capa sem camada de texto)."""
    return ExtractedDocument(
        page_count=2,
        blocks=[
            TableBlock(
                page=2,
                section=None,
                index=1,
                title=None,
                unit="R$ mil",
                headers=["2T26"],
                rows=[["Receita", "1"]],
            )
        ],
    )


def _run_with_cover_missing(
    engine: Engine,
    tmp_path: Path,
    client: FakeEmbeddingClient,
    entry: SourceEntry,
    downloader: FakeDownloader,
) -> RunReport:
    return run_ingestion(
        engine,
        [entry],
        data_dir=tmp_path,
        embedder=_service(client),
        downloader=downloader,
        extract=lambda path, page_range: keep_pages(_cover_missing_extract(path), page_range),
    )


def test_quarter_from_pdfplumber_cover_text_is_used_when_docling_has_none(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        pipeline, "page_one_text_with_pdfplumber", lambda _path: "RELATÓRIO DE DESEMPENHO 3T26"
    )
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"3T26": _pdf("3T")})

    report = _run_with_cover_missing(
        engine, tmp_path, client, _entry("3T26", 3, date(2026, 10, 21)), downloader
    )

    assert report.documents[0].status == "embedded"


def test_different_quarter_from_cover_text_still_fails(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        pipeline, "page_one_text_with_pdfplumber", lambda _path: "RELATÓRIO DE DESEMPENHO 2T26"
    )
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"3T26": _pdf("2T")})

    report = _run_with_cover_missing(
        engine, tmp_path, client, _entry("3T26", 3, date(2026, 10, 21)), downloader
    )

    assert report.documents[0].status == "failed"
    assert "não bate" in (report.documents[0].error or "")
    assert client.batch_sizes == []


def _run_range(
    engine: Engine,
    tmp_path: Path,
    client: FakeEmbeddingClient,
    entry: SourceEntry,
    downloader: FakeDownloader,
) -> RunReport:
    return run_ingestion(
        engine,
        [entry],
        data_dir=tmp_path,
        embedder=_service(client),
        downloader=downloader,
        extract=paged_fake_extract,
    )


def _range_entry(first: int, last: int | None) -> SourceEntry:
    return SourceEntry(
        ticker="WEGE3",
        fiscal_year=2026,
        fiscal_quarter=3,
        quarter_label="3T26",
        published_at=date(2026, 10, 21),
        source_url="https://files.example.invalid/weg-3t26.pdf",
        first_page=first,
        last_page=last,
    )


def test_page_range_keeps_the_original_page_numbers(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipeline, "page_one_text_with_pdfplumber", lambda _path: "RELEASE 3T26")
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"3T26": _pdf("3T")})

    report = _run_range(engine, tmp_path, client, _range_entry(2, 2), downloader)

    assert report.documents[0].status == "embedded"
    with Session(engine) as session:
        pages = set(session.scalars(select(Chunk.page)))
    assert pages == {2}


def test_changing_the_page_range_reprocesses_without_force(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipeline, "page_one_text_with_pdfplumber", lambda _path: "RELEASE 3T26")
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"3T26": _pdf("3T")})
    _run_range(engine, tmp_path, client, _range_entry(1, None), downloader)

    report = _run_range(engine, tmp_path, client, _range_entry(1, 1), downloader)

    assert report.documents[0].status == "embedded"
    assert _document(engine, 3).extractor == "docling-2.156.0@p1-1"


def test_last_page_beyond_the_pdf_fails_the_document(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipeline, "page_one_text_with_pdfplumber", lambda _path: "RELEASE 3T26")
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"3T26": _pdf("3T")})

    report = _run_range(engine, tmp_path, client, _range_entry(1, 9), downloader)

    assert report.documents[0].status == "failed"
    assert "passa do número de páginas" in (report.documents[0].error or "")
    assert client.batch_sizes == []


def _must_not_extract(path: Path, page_range: tuple[int, int] | None = None) -> ExtractedDocument:
    raise AssertionError("a retomada não deveria reextrair o PDF")


def _interrupt(engine: Engine) -> None:
    """Deixa o documento como uma execução que falhou no embedding no meio do caminho."""
    with Session(engine) as session, session.begin():
        session.execute(update(Chunk).where(Chunk.id % 3 == 0).values(embedding=None))
        document = session.scalars(select(Document)).one()
        document.status = "failed"
        document.error = "embedding: ClientError"


def test_resume_skips_extraction_and_embeds_only_pending(engine: Engine, tmp_path: Path) -> None:
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"2T26": _pdf("2T")})
    entries = [_entry("2T26", 2, date(2026, 7, 22))]
    _run(engine, entries, tmp_path, downloader, client)
    total = _chunk_count(engine)
    _interrupt(engine)
    pending = _pending_count(engine)
    before = sum(client.batch_sizes)

    report = run_ingestion(
        engine,
        entries,
        data_dir=tmp_path,
        embedder=_service(client),
        downloader=downloader,
        extract=_must_not_extract,
    )

    assert report.documents[0].status == "embedded"
    assert 0 < pending < total
    assert sum(client.batch_sizes) - before == pending
    assert _pending_count(engine) == 0
    assert _chunk_count(engine) == total


def test_resume_is_not_taken_when_forced(engine: Engine, tmp_path: Path) -> None:
    client = FakeEmbeddingClient()
    downloader = FakeDownloader({"2T26": _pdf("2T")})
    entries = [_entry("2T26", 2, date(2026, 7, 22))]
    _run(engine, entries, tmp_path, downloader, client)
    _interrupt(engine)
    extracted: list[Path] = []

    def counting_extract(
        path: Path, page_range: tuple[int, int] | None = None
    ) -> ExtractedDocument:
        extracted.append(path)
        return paged_fake_extract(path, page_range)

    run_ingestion(
        engine,
        entries,
        data_dir=tmp_path,
        embedder=_service(client),
        downloader=downloader,
        extract=counting_extract,
        force=True,
    )

    assert len(extracted) == 1
    assert _pending_count(engine) == 0
