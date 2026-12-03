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
