"""Download dos PDFs com httpx: timeout, retry com backoff e verificação do conteúdo."""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

import httpx
from tenacity import (
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)
from tenacity.wait import wait_base

from ridar.ingest.catalog import SourceEntry

PDF_CONTENT_TYPE = "application/pdf"
PDF_MAGIC = b"%PDF-"
HTTP_TIMEOUT = httpx.Timeout(60.0, connect=10.0)


class IngestError(Exception):
    """Falha esperada de uma etapa de ingestão; o documento é marcado como failed."""


class DownloadError(IngestError):
    pass


@dataclass(frozen=True)
class DownloadResult:
    path: Path
    sha256: str
    size_bytes: int


def pdf_path_for(entry: SourceEntry, data_dir: Path) -> Path:
    return data_dir / f"{entry.ticker}_{entry.quarter_label}.pdf"


def download_pdf(
    entry: SourceEntry,
    data_dir: Path,
    *,
    client: httpx.Client | None = None,
    max_attempts: int = 3,
    wait: wait_base | None = None,
) -> DownloadResult:
    """Baixa o PDF do catálogo para data_dir, valida o content-type e calcula o sha256."""
    data_dir.mkdir(parents=True, exist_ok=True)
    dest = pdf_path_for(entry, data_dir)
    owns_client = client is None
    http = client or httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=True)
    retryer = Retrying(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(max_attempts),
        wait=wait or wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    try:
        response = retryer(_get, http, entry.source_url)
    except httpx.HTTPError as exc:
        raise DownloadError(
            f"{entry.ticker} {entry.quarter_label}: falha no download ({type(exc).__name__})"
        ) from exc
    finally:
        if owns_client:
            http.close()

    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != PDF_CONTENT_TYPE:
        raise DownloadError(
            f"{entry.ticker} {entry.quarter_label}: content-type inesperado "
            f"({content_type or 'ausente'})"
        )
    body = response.content
    if not body.startswith(PDF_MAGIC):
        raise DownloadError(f"{entry.ticker} {entry.quarter_label}: conteúdo não é um PDF")

    tmp = dest.parent / (dest.name + ".part")
    tmp.write_bytes(body)
    os.replace(tmp, dest)
    return DownloadResult(
        path=dest,
        sha256=hashlib.sha256(body).hexdigest(),
        size_bytes=len(body),
    )


def local_pdf(entry: SourceEntry, data_dir: Path) -> DownloadResult:
    """Usa um PDF baixado à mão em data_dir/<ticker>_<trimestre>.pdf, sem chamar a URL.

    A URL oficial do catálogo continua sendo a origem do documento; só o download é pulado.
    """
    path = pdf_path_for(entry, data_dir)
    if not path.is_file():
        raise DownloadError(
            f"{entry.ticker} {entry.quarter_label}: PDF local não encontrado ({path.name})"
        )
    body = path.read_bytes()
    if not body.startswith(PDF_MAGIC):
        raise DownloadError(
            f"{entry.ticker} {entry.quarter_label}: o arquivo local não começa com %PDF"
        )
    return DownloadResult(
        path=path,
        sha256=hashlib.sha256(body).hexdigest(),
        size_bytes=len(body),
    )


def _get(http: httpx.Client, url: str) -> httpx.Response:
    response = http.get(url)
    response.raise_for_status()
    return response


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or code >= 500
    return False
