"""Limites da demo sem banco: janela do limitador, IP, chave do cache, custo e orçamento."""

import threading

import pytest

from ridar.core.config import Settings
from ridar.rag.budget import BudgetGate, Prices, cost_usd, worst_case_usd
from ridar.rag.limits import AnswerCache, RateLimiter, cache_key, client_ip

PRICES = Prices(input_per_m=0.3, cached_per_m=0.006, output_per_m=1.2)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# --- limitador por IP ---


def test_rate_limiter_allows_limit_then_reports_retry_after() -> None:
    clock = Clock()
    limiter = RateLimiter(limit=3, window_s=600, clock=clock)

    assert [limiter.check("1.2.3.4") for _ in range(3)] == [None, None, None]
    clock.now += 100
    assert limiter.check("1.2.3.4") == 500


def test_rate_limiter_window_slides() -> None:
    clock = Clock()
    limiter = RateLimiter(limit=2, window_s=600, clock=clock)
    assert limiter.check("a") is None
    clock.now += 300
    assert limiter.check("a") is None
    assert limiter.check("a") == 300
    clock.now += 300  # a 1ª pergunta sai da janela
    assert limiter.check("a") is None


def test_rate_limiter_counts_each_ip_separately() -> None:
    limiter = RateLimiter(limit=1, window_s=600, clock=Clock())
    assert limiter.check("a") is None
    assert limiter.check("b") is None
    assert limiter.check("a") is not None


def test_rate_limiter_is_safe_across_threads() -> None:
    limiter = RateLimiter(limit=50, window_s=600, clock=Clock())
    accepted: list[bool] = []
    lock = threading.Lock()

    def hit() -> None:
        result = limiter.check("ip") is None
        with lock:
            accepted.append(result)

    threads = [threading.Thread(target=hit) for _ in range(120)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(accepted) == 50


# --- IP do cliente ---


def test_forwarded_for_is_ignored_without_trust_proxy() -> None:
    assert client_ip("10.0.0.1", "9.9.9.9", trust_proxy=False) == "10.0.0.1"


def test_forwarded_for_uses_last_value_with_trust_proxy() -> None:
    # Valores à esquerda podem ser forjados pelo cliente; o último foi anexado pelo proxy.
    assert client_ip("10.0.0.1", "6.6.6.6, 203.0.113.7", trust_proxy=True) == "203.0.113.7"


def test_client_ip_falls_back_to_peer() -> None:
    assert client_ip("10.0.0.1", None, trust_proxy=True) == "10.0.0.1"
    assert client_ip(None, None, trust_proxy=False) == "desconhecido"


# --- cache ---


def test_cache_key_normalizes_case_and_spaces() -> None:
    a = cache_key("  Qual  a RECEITA da WEG?  ", "WEGE3", "3T26")
    b = cache_key("qual a receita da weg?", "WEGE3", "3T26")
    assert a == b


def test_cache_key_keeps_filters_apart() -> None:
    base = cache_key("qual a receita?", "WEGE3", "3T26")
    assert base != cache_key("qual a receita?", "PETR4", "3T26")
    assert base != cache_key("qual a receita?", "WEGE3", "2T26")
    assert base != cache_key("qual a receita?", None, None)


def test_answer_cache_expires_after_ttl() -> None:
    clock = Clock()
    cache: AnswerCache[str] = AnswerCache(max_entries=10, ttl_s=86400, clock=clock)
    cache.put("k", "v")
    clock.now += 86399
    assert cache.get("k") == "v"
    clock.now += 2
    assert cache.get("k") is None


def test_answer_cache_evicts_oldest_entry() -> None:
    cache: AnswerCache[str] = AnswerCache(max_entries=2, ttl_s=60, clock=Clock())
    cache.put("a", "1")
    cache.put("b", "2")
    cache.put("c", "3")
    assert cache.get("a") is None
    assert cache.get("b") == "2"
    assert cache.get("c") == "3"


# --- custo ---


def test_cost_counts_cache_miss_cache_hit_and_output_separately() -> None:
    # 1000 de entrada, 600 vindos do cache, 100 de saída.
    expected = (400 * 0.3 + 600 * 0.006 + 100 * 1.2) / 1_000_000
    assert cost_usd(PRICES, 1000, 600, 100) == pytest.approx(expected)


def test_worst_case_covers_every_attempt_at_full_context_and_output() -> None:
    per_attempt = (12000 * 0.3 + 1024 * 1.2) / 1_000_000
    assert worst_case_usd(PRICES, 12000, 1024, 2) == pytest.approx(2 * per_attempt)


# --- orçamento ---


def test_budget_gate_refuses_when_spent_plus_margin_exceeds_budget() -> None:
    gate = BudgetGate(budget_usd=2.0)
    with gate.hold(0.5, lambda: 1.6) as fits:
        assert fits is False
    with gate.hold(0.5, lambda: 1.5) as fits:
        assert fits is True


def test_budget_gate_reservation_blocks_parallel_calls_until_released() -> None:
    gate = BudgetGate(budget_usd=1.0)
    with gate.hold(0.6, lambda: 0.0) as first:
        assert first is True
        with gate.hold(0.6, lambda: 0.0) as second:
            assert second is False
    with gate.hold(0.6, lambda: 0.0) as third:
        assert third is True


def test_budget_gate_releases_reservation_on_error() -> None:
    gate = BudgetGate(budget_usd=1.0)
    with pytest.raises(RuntimeError), gate.hold(0.9, lambda: 0.0):
        raise RuntimeError("falha no provedor")
    with gate.hold(0.9, lambda: 0.0) as fits:
        assert fits is True


# --- configuração ---


def test_demo_defaults_match_the_agreed_values() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.rate_limit_per_ip == 10
    assert settings.rate_limit_window_s == 600
    assert settings.trust_proxy is False
    assert settings.daily_ask_limit == 300
    assert settings.deepseek_budget_usd == 2.0
    assert settings.cache_max == 200
    assert settings.cache_ttl_s == 86400


def test_demo_limits_can_be_set_by_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_PER_IP", "3")
    monkeypatch.setenv("TRUST_PROXY", "true")
    monkeypatch.setenv("DEEPSEEK_BUDGET_USD", "0.5")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.rate_limit_per_ip == 3
    assert settings.trust_proxy is True
    assert settings.deepseek_budget_usd == 0.5
