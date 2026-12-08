"""A API importa e responde sem as variáveis do banco (como no job de unit do CI)."""

import pytest
from fastapi.testclient import TestClient

from ridar.api.main import app as module_app
from ridar.api.main import create_app
from ridar.core.config import Settings, get_settings
from ridar.core.db import get_engine

POSTGRES_VARIABLES = (
    "DATABASE_URL",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
)


def test_module_app_is_importable() -> None:
    assert module_app.title == "RIdar"


def test_health_answers_503_without_database_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in POSTGRES_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    # Ignora o .env local: o cenário é o do CI, sem nenhuma variável do banco.
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()
    get_engine.cache_clear()
    try:
        response = TestClient(create_app()).get("/health")
    finally:
        get_settings.cache_clear()
        get_engine.cache_clear()

    assert response.status_code == 503
    assert response.json() == {"status": "error"}
