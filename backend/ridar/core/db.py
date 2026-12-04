from functools import lru_cache

import structlog
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from ridar.core.config import get_settings

log = structlog.get_logger(__name__)


@lru_cache
def get_engine() -> Engine:
    """Engine síncrona única do processo, criada na primeira chamada."""
    return create_engine(get_settings().database_url, pool_pre_ping=True)


def get_engine_if_configured() -> Engine | None:
    """Para /health: sem as variáveis POSTGRES_* o app responde 503 em vez de falhar."""
    try:
        return get_engine()
    except ValidationError:
        return None


def check_database(engine: Engine) -> bool:
    """Retorna True se o banco responde a SELECT 1; loga e retorna False caso contrário."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        log.warning("database_unavailable", error_type=type(exc).__name__)
        return False
    return True
