import hashlib
from datetime import date
from pathlib import Path

import httpx
import pytest
import respx
from tenacity import wait_none

from ridar.ingest.catalog import SourceEntry
from ridar.ingest.download import DownloadError, download_pdf, local_pdf
from tests.pdf_factory import PageSpec, make_pdf

URL = "https://files.example.invalid/weg-2t26.pdf"


def _entry() -> SourceEntry:
    return SourceEntry(
        ticker="WEGE3",
        fiscal_year=2026,
        fiscal_quarter=2,
        quarter_label="2T26",
        published_at=date(2026, 7, 22),
        source_url=URL,
    )


def _pdf() -> bytes:
    return make_pdf([PageSpec(lines=("RELEASE DE RESULTADOS", "2T 2026"))])


def test_saves_pdf_with_sha256(tmp_path: Path) -> None:
    body = _pdf()
    with respx.mock:
        respx.get(URL).mock(
            return_value=httpx.Response(
                200, content=body, headers={"content-type": "application/pdf"}
            )
        )
        result = download_pdf(_entry(), tmp_path, wait=wait_none())

    assert result.path == tmp_path / "WEGE3_2T26.pdf"
    assert result.path.read_bytes() == body
    assert result.sha256 == hashlib.sha256(body).hexdigest()
    assert result.size_bytes == len(body)


def test_rejects_unexpected_content_type(tmp_path: Path) -> None:
    with respx.mock:
        respx.get(URL).mock(
            return_value=httpx.Response(
                200, content=b"<html></html>", headers={"content-type": "text/html"}
            )
        )
        with pytest.raises(DownloadError, match="content-type"):
            download_pdf(_entry(), tmp_path, wait=wait_none())


def test_rejects_body_that_is_not_pdf(tmp_path: Path) -> None:
    with respx.mock:
        respx.get(URL).mock(
            return_value=httpx.Response(
                200, content=b"nao e pdf", headers={"content-type": "application/pdf"}
            )
        )
        with pytest.raises(DownloadError, match="não é um PDF"):
            download_pdf(_entry(), tmp_path, wait=wait_none())


def test_client_error_is_not_retried(tmp_path: Path) -> None:
    with respx.mock:
        route = respx.get(URL).mock(return_value=httpx.Response(404))
        with pytest.raises(DownloadError):
            download_pdf(_entry(), tmp_path, wait=wait_none())

    assert route.call_count == 1


def test_server_error_is_retried_then_fails(tmp_path: Path) -> None:
    with respx.mock:
        route = respx.get(URL).mock(return_value=httpx.Response(500))
        with pytest.raises(DownloadError):
            download_pdf(_entry(), tmp_path, max_attempts=3, wait=wait_none())

    assert route.call_count == 3


def test_transient_error_recovers(tmp_path: Path) -> None:
    body = _pdf()
    with respx.mock:
        route = respx.get(URL).mock(
            side_effect=[
                httpx.Response(503),
                httpx.Response(200, content=body, headers={"content-type": "application/pdf"}),
            ]
        )
        result = download_pdf(_entry(), tmp_path, wait=wait_none())

    assert route.call_count == 2
    assert result.path.read_bytes() == body


def test_local_pdf_uses_the_file_downloaded_by_hand(tmp_path: Path) -> None:
    body = _pdf()
    (tmp_path / "WEGE3_2T26.pdf").write_bytes(body)

    result = local_pdf(_entry(), tmp_path)

    assert result.path == tmp_path / "WEGE3_2T26.pdf"
    assert result.sha256 == hashlib.sha256(body).hexdigest()
    assert result.size_bytes == len(body)


def test_local_pdf_fails_when_the_file_is_missing(tmp_path: Path) -> None:
    with pytest.raises(DownloadError, match="PDF local não encontrado"):
        local_pdf(_entry(), tmp_path)


def test_local_pdf_rejects_a_file_that_is_not_pdf(tmp_path: Path) -> None:
    (tmp_path / "WEGE3_2T26.pdf").write_bytes(b"<HTML>Access Denied</HTML>")

    with pytest.raises(DownloadError, match="não começa com %PDF"):
        local_pdf(_entry(), tmp_path)


def test_local_pdf_does_not_touch_the_network(tmp_path: Path) -> None:
    (tmp_path / "WEGE3_2T26.pdf").write_bytes(_pdf())

    with respx.mock(assert_all_mocked=True, assert_all_called=False) as mock:
        local_pdf(_entry(), tmp_path)

    assert mock.calls.call_count == 0
