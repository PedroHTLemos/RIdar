"""Fixtures de banco para os testes de integração: Postgres real (pgvector), schema recriado.

Rodam só com RIDAR_TEST_PG_HOST definido. O banco precisa ter nome terminado em _test.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, create_engine, text

from ridar.core.config import BACKEND_DIR

pytestmark = pytest.mark.skipif(
    not os.environ.get("RIDAR_TEST_PG_HOST"),
    reason="defina RIDAR_TEST_PG_HOST para rodar os testes de banco",
)


def _url() -> URL:
    database = os.environ.get("RIDAR_TEST_PG_DB", "ridar_test")
    if not database.endswith("_test"):
        raise RuntimeError("o banco de teste precisa terminar em _test")
    return URL.create(
        "postgresql+psycopg",
        username=os.environ.get("RIDAR_TEST_PG_USER", "ridar"),
        password=os.environ.get("RIDAR_TEST_PG_PASSWORD") or None,
        host=os.environ["RIDAR_TEST_PG_HOST"],
        port=int(os.environ.get("RIDAR_TEST_PG_PORT", "5432")),
        database=database,
    )


@pytest.fixture
def engine() -> Iterator[Engine]:
    eng = create_engine(_url())
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    yield eng
    eng.dispose()
