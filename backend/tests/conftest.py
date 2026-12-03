from collections.abc import Iterator

import pytest

from ridar.core.config import get_settings

TEST_ENV = {
    "POSTGRES_HOST": "db.test.invalid",
    "POSTGRES_PORT": "5432",
    "POSTGRES_USER": "ridar_test",
    "POSTGRES_PASSWORD": "test-only-value",
    "POSTGRES_DB": "ridar_test",
    "GEMINI_API_KEY": "gemini-test-value",
    "DEEPSEEK_API_KEY": "deepseek-test-value",
}


@pytest.fixture(autouse=True)
def _settings_for_tests(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Define variáveis de teste e recalcula as settings em cada teste.

    Os testes unitários nunca conectam ao banco: o health usa um engine mockado.
    """
    for name, value in TEST_ENV.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
