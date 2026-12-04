from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from ridar.api.main import create_app
from ridar.core.db import get_engine_if_configured


@pytest.fixture
def engine() -> MagicMock:
    return MagicMock(spec=Engine)


@pytest.fixture
def app(engine: MagicMock) -> Iterator[FastAPI]:
    application = create_app()
    application.dependency_overrides[get_engine_if_configured] = lambda: engine
    yield application
    application.dependency_overrides.clear()


def test_health_ok_when_database_answers(app: FastAPI, engine: MagicMock) -> None:
    conn = engine.connect.return_value.__enter__.return_value

    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    conn.execute.assert_called_once()


def test_health_503_when_database_is_down(app: FastAPI, engine: MagicMock) -> None:
    engine.connect.side_effect = OperationalError("SELECT 1", {}, Exception("connection refused"))

    response = TestClient(app).get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error"}
