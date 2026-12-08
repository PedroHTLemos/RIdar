from pathlib import Path

import pytest
from sqlalchemy.engine import URL

from ridar.core.config import Settings

PASSWORD = "test-only-value"
GEMINI_KEY = "gemini-test-value"
DEEPSEEK_KEY = "deepseek-test-value"


def test_settings_read_from_environment() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.postgres_host == "db.test.invalid"
    assert settings.postgres_port == 5432
    assert settings.postgres_user == "ridar_test"
    assert settings.postgres_password is not None
    assert settings.postgres_password.get_secret_value() == PASSWORD
    assert settings.postgres_db == "ridar_test"
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == GEMINI_KEY
    assert settings.deepseek_api_key is not None
    assert settings.deepseek_api_key.get_secret_value() == DEEPSEEK_KEY


def test_database_url_is_built_from_parts() -> None:
    url = Settings(_env_file=None).database_url  # type: ignore[call-arg]

    assert isinstance(url, URL)
    assert url.drivername == "postgresql+psycopg"
    assert url.host == "db.test.invalid"
    assert url.port == 5432
    assert url.username == "ridar_test"
    assert url.password == PASSWORD
    assert url.database == "ridar_test"


def test_port_defaults_to_5432(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POSTGRES_PORT", raising=False)

    assert Settings(_env_file=None).postgres_port == 5432  # type: ignore[call-arg]


def test_settings_defaults_match_stack() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.gemini_embedding_model == "gemini-embedding-001"
    assert settings.embedding_dimensions == 1536
    assert settings.deepseek_model == "deepseek-flash"
    assert settings.deepseek_base_url == "https://api.deepseek.com"


def test_secrets_are_not_printed() -> None:
    rendered = repr(Settings(_env_file=None))  # type: ignore[call-arg]

    assert PASSWORD not in rendered
    assert GEMINI_KEY not in rendered
    assert DEEPSEEK_KEY not in rendered


def test_postgres_password_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    with pytest.raises(ValueError):
        Settings(_env_file=None)  # type: ignore[call-arg]


NEON_DIRECT = "postgresql://neon_owner:neon-secret-value@ep-test.sa-east-1.aws.neon.invalid/neondb?sslmode=require"


def test_database_url_takes_precedence_over_postgres_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", NEON_DIRECT)

    url = Settings(_env_file=None).database_url  # type: ignore[call-arg]

    assert url.drivername == "postgresql+psycopg"
    assert url.host == "ep-test.sa-east-1.aws.neon.invalid"
    assert url.username == "neon_owner"
    assert url.password == "neon-secret-value"
    assert url.database == "neondb"
    assert url.query == {"sslmode": "require"}


def test_postgresql_scheme_is_converted_to_psycopg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@h.invalid/db")

    url = Settings(_env_file=None).database_url  # type: ignore[call-arg]

    assert url.drivername == "postgresql+psycopg"


def test_database_url_alone_is_enough(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("POSTGRES_HOST", "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", NEON_DIRECT)

    assert Settings(_env_file=None).database_url.host == (  # type: ignore[call-arg]
        "ep-test.sa-east-1.aws.neon.invalid"
    )


def test_missing_database_configuration_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DATABASE_URL", "POSTGRES_HOST", "POSTGRES_USER", "POSTGRES_DB"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(_env_file=None)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "raw",
    [
        "not-a-url neon-secret-value",
        "postgresql+mysqldb://neon_owner:neon-secret-value@h.invalid/db",
    ],
)
def test_invalid_database_url_does_not_leak_the_url(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    monkeypatch.setenv("DATABASE_URL", raw)

    with pytest.raises(ValueError) as excinfo:
        Settings(_env_file=None)  # type: ignore[call-arg]

    assert "neon-secret-value" not in str(excinfo.value)
    assert "neon_owner" not in str(excinfo.value)


def test_database_url_password_is_not_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", NEON_DIRECT)

    assert "neon-secret-value" not in repr(Settings(_env_file=None))  # type: ignore[call-arg]


def test_unknown_keys_from_env_file_are_ignored(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        'NEON_DATABASE_URL="postgresql://x:y@h.invalid/db"\n'
        'NEON_API_URL_POOLED="postgresql://x:y@h.invalid/db"\n'
        "CHAVE_QUE_NAO_EXISTE=1\n"
    )

    settings = Settings(_env_file=env_file)  # type: ignore[call-arg]

    assert settings.postgres_host == "db.test.invalid"
