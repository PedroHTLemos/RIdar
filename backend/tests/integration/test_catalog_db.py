import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from ridar.api.deps import get_embedder, get_llm
from ridar.api.main import create_app
from ridar.core.config import get_settings
from ridar.core.db import get_engine
from ridar.db.models import Document


def _document(session: Session, ticker: str, quarter: int, sha: str, status: str) -> None:
    session.add(
        Document(
            ticker=ticker,
            quarter_label=f"{quarter}T26",
            fiscal_year=2026,
            fiscal_quarter=quarter,
            published_at=dt.date(2026, 10, 21),
            source_url=f"https://files.example.invalid/{ticker.lower()}-{quarter}t26.pdf",
            sha256=sha * 64,
            status=status,
        )
    )


@pytest.fixture
def base(engine: Engine) -> Engine:
    with Session(engine) as session, session.begin():
        _document(session, "WEGE3", 3, "a", "embedded")
        _document(session, "WEGE3", 2, "b", "embedded")
        _document(session, "PETR4", 2, "c", "failed")  # não embedado: fora do catálogo
        _document(session, "ITUB4", 3, "d", "extracted")  # não embedado: fora do catálogo
    return engine


def _client(engine: Engine) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_embedder] = lambda: None
    app.dependency_overrides[get_llm] = lambda: None
    return TestClient(app)


def test_catalog_lists_only_embedded_quarters_in_order(base: Engine) -> None:
    response = _client(base).get("/catalog")

    assert response.status_code == 200
    assert response.json() == [
        {"ticker": "WEGE3", "name": "WEG S.A.", "quarters": ["2T26", "3T26"]},
    ]


def test_cors_allows_only_configured_origins(base: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, https://ridar.example.invalid")
    get_settings.cache_clear()
    try:
        client = _client(base)
        allowed = client.options(
            "/catalog",
            headers={
                "Origin": "https://ridar.example.invalid",
                "Access-Control-Request-Method": "GET",
            },
        )
        blocked = client.options(
            "/catalog",
            headers={
                "Origin": "https://outro.example.invalid",
                "Access-Control-Request-Method": "GET",
            },
        )
    finally:
        get_settings.cache_clear()

    assert allowed.headers.get("access-control-allow-origin") == "https://ridar.example.invalid"
    assert "access-control-allow-origin" not in blocked.headers
