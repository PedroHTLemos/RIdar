from collections.abc import Iterator

import pytest

from ridar.api.deps import get_answer_cache, get_budget_gate, get_rate_limiter
from ridar.core.config import Settings, get_settings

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
    O .env local é ignorado e DATABASE_URL é removida: nenhum teste pode apontar para
    o banco de produção, mesmo que ele esteja configurado na máquina.
    """
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for name, value in TEST_ENV.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    # Estado do processo (limite por IP, orçamento, cache) não pode vazar entre testes.
    get_rate_limiter.cache_clear()
    get_budget_gate.cache_clear()
    get_answer_cache.cache_clear()
    yield
    get_settings.cache_clear()
    get_rate_limiter.cache_clear()
    get_budget_gate.cache_clear()
    get_answer_cache.cache_clear()
