"""Fixtures de banco para os testes de integração: Postgres com pgvector, schema migrado.

Onde o banco vem:
- RIDAR_TEST_PG_HOST definida: usa esse banco (o compose local, por exemplo). Mais rápido no
  dia a dia.
- Sem ela: sobe um Postgres descartável com Testcontainers (precisa de Docker). Sem Docker, os
  testes de integração são pulados com mensagem clara. No CI (variável CI=true) a falha é erro,
  para o job não ficar verde sem rodar os testes.

Em qualquer dos dois casos, a migração roda uma vez por sessão. Antes de cada teste, as tabelas
são esvaziadas (TRUNCATE ... RESTART IDENTITY) e a carga inicial da migração (tabela companies,
gravada na 0001) é restaurada. Assim cada teste começa como começava com o schema recriado.
"""

import os
import secrets
from collections.abc import Iterator
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, create_engine, text

from ridar.core.config import BACKEND_DIR

# Mesma imagem do compose e do Neon. Constante única: trocar a versão aqui troca em todo lugar.
PG_IMAGE = "pgvector/pgvector:0.8.7-pg18-trixie"
PG_DB = "ridar_test"
PG_USER = "ridar"


def _url_externa() -> URL:
    database = os.environ.get("RIDAR_TEST_PG_DB", PG_DB)
    if not database.endswith("_test"):
        raise RuntimeError("o banco de teste precisa terminar em _test")
    return URL.create(
        "postgresql+psycopg",
        username=os.environ.get("RIDAR_TEST_PG_USER", PG_USER),
        password=os.environ.get("RIDAR_TEST_PG_PASSWORD") or None,
        host=os.environ["RIDAR_TEST_PG_HOST"],
        port=int(os.environ.get("RIDAR_TEST_PG_PORT", "5432")),
        database=database,
    )


@pytest.fixture(scope="session")
def _banco_url() -> Iterator[URL]:
    if os.environ.get("RIDAR_TEST_PG_HOST"):
        yield _url_externa()
        return
    from testcontainers.community.postgres import PostgresContainer

    # Senha nova a cada sessão, só na memória: o container é descartável e nada grava a senha.
    senha = secrets.token_urlsafe(16)
    try:
        container = PostgresContainer(
            PG_IMAGE, username=PG_USER, password=senha, dbname=PG_DB, driver="psycopg"
        )
        container.start()
    except Exception as exc:
        if os.environ.get("CI"):
            raise
        pytest.skip(
            "Docker indisponível: os testes de integração foram pulados. "
            f"Suba o Docker ou defina RIDAR_TEST_PG_HOST ({exc.__class__.__name__})."
        )
    try:
        yield URL.create(
            "postgresql+psycopg",
            username=PG_USER,
            password=senha,
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(5432)),
            database=PG_DB,
        )
    finally:
        container.stop()


@pytest.fixture(scope="session")
def _banco(_banco_url: URL) -> Iterator[tuple[Engine, list[dict[str, Any]]]]:
    """Engine com o schema migrado e a carga inicial de companies (a semente da migração)."""
    eng = create_engine(_banco_url)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
        semente = [dict(row._mapping) for row in conn.execute(text("SELECT * FROM companies"))]
    yield eng, semente
    eng.dispose()


@pytest.fixture
def engine(_banco: tuple[Engine, list[dict[str, Any]]]) -> Iterator[Engine]:
    """Mesmo banco migrado da sessão: tabelas esvaziadas e companies restaurada antes do teste."""
    eng, semente = _banco
    with eng.begin() as conn:
        tabelas = conn.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                "AND tablename <> 'alembic_version'"
            )
        ).scalars()
        nomes = [f'"{t}"' for t in tabelas]
        if nomes:
            conn.execute(text(f"TRUNCATE {', '.join(nomes)} RESTART IDENTITY CASCADE"))
        for linha in semente:
            colunas = ", ".join(linha)
            valores = ", ".join(f":{c}" for c in linha)
            conn.execute(text(f"INSERT INTO companies ({colunas}) VALUES ({valores})"), linha)
    yield eng
