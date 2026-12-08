"""Limites da demo contra Postgres real. Gemini e DeepSeek são falsos e contam as chamadas."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from ridar.api.deps import get_embedder, get_llm
from ridar.api.main import create_app
from ridar.clients.deepseek import LLMReply
from ridar.core.db import get_engine
from ridar.db.models import AskLog
from ridar.rag.budget import BudgetGate, Prices
from ridar.rag.service import DemoGuard, ask
from tests.integration.test_ask_db import MODEL, FakeEmbedder, FakeLLM, _logs, base, unit

__all__ = ["base"]

PRICES = Prices(input_per_m=0.3, cached_per_m=0.006, output_per_m=1.2)
CITED = (
    '{"answer": "A receita foi R$ 10.860.809 mil [1].", "refused": false, '
    '"reason": null, "cited": [1]}'
)
QUESTION = "Qual a receita da WEG no 3T26?"


def _guard(daily_limit: int = 300, budget_usd: float = 2.0) -> DemoGuard:
    return DemoGuard(
        daily_limit=daily_limit,
        gate=BudgetGate(budget_usd),
        prices=PRICES,
        max_input_tokens=12000,
    )


def _run(engine: Engine, guard: DemoGuard, llm: Any, embedder: Any) -> Any:
    return ask(
        QUESTION,
        ticker="WEGE3",
        quarter="3Q26",
        engine=engine,
        embedder=embedder,
        llm=llm,
        embedding_model=MODEL,
        top_k=8,
        min_similarity=0.68,
        guard=guard,
    )


def _insert_log(engine: Engine, *, provider_called: bool, cost: float = 0.0) -> None:
    with Session(engine) as session, session.begin():
        session.add(
            AskLog(
                question="pergunta anterior",
                refused=False,
                latency_ms={"embed": 0, "search": 0, "llm": 0, "total": 0},
                model="deepseek-flash",
                prompt_version="test",
                provider_called=provider_called,
                cost_usd=cost,
            )
        )


def test_daily_limit_counts_only_questions_that_reached_a_provider(base: Engine) -> None:
    _insert_log(base, provider_called=True)
    _insert_log(base, provider_called=True)
    _insert_log(base, provider_called=False)  # recusa antecipada: não conta
    embedder, llm = FakeEmbedder(unit(0)), FakeLLM(CITED)

    outcome = _run(base, _guard(daily_limit=2), llm, embedder)

    assert outcome.refused is True
    assert outcome.refusal_reason == "daily_limit"
    assert embedder.calls == 0
    assert llm.calls == 0
    assert _logs(base)[-1].refusal_reason == "daily_limit"
    assert _logs(base)[-1].provider_called is False


def test_below_daily_limit_the_question_is_answered(base: Engine) -> None:
    _insert_log(base, provider_called=True)
    embedder, llm = FakeEmbedder(unit(0)), FakeLLM(CITED)

    outcome = _run(base, _guard(daily_limit=2), llm, embedder)

    assert outcome.refused is False
    assert embedder.calls == 1
    assert llm.calls == 1


def test_budget_refuses_before_calling_deepseek(base: Engine) -> None:
    # Gasto de 0,015 já registrado. A reserva usa os trechos reais (estimativa), que é bem maior
    # que 0,0001: com orçamento 0,0151, a chamada não cabe e nem sai.
    _insert_log(base, provider_called=True, cost=0.015)
    embedder, llm = FakeEmbedder(unit(0)), FakeLLM(CITED)

    outcome = _run(base, _guard(budget_usd=0.0151), llm, embedder)

    assert outcome.refused is True
    assert outcome.refusal_reason == "budget_exhausted"
    assert llm.calls == 0
    assert _logs(base)[-1].refusal_reason == "budget_exhausted"


def test_answered_question_records_its_real_cost(base: Engine) -> None:
    llm = FakeLLM(CITED)  # 900 de entrada, 512 do cache, 40 de saída

    _run(base, _guard(), llm, FakeEmbedder(unit(0)))

    row = _logs(base)[-1]
    expected = (388 * 0.3 + 512 * 0.006 + 40 * 1.2) / 1_000_000
    assert row.provider_called is True
    assert row.cost_usd == pytest.approx(expected)


class _EmptyThenFails:
    """1ª resposta vazia (com uso cobrado) e 2ª falha: o gasto precisa ser registrado."""

    model = "deepseek-flash"

    def __init__(self) -> None:
        self.calls = 0

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        self.calls += 1
        if self.calls == 1:
            return LLMReply(content="", input_tokens=900, output_tokens=40, cache_hit_tokens=512)
        raise RuntimeError("falha simulada")


def test_failed_call_still_records_its_cost_and_error(base: Engine) -> None:
    with pytest.raises(RuntimeError):
        _run(base, _guard(), _EmptyThenFails(), FakeEmbedder(unit(0)))

    row = _logs(base)[-1]
    expected = (388 * 0.3 + 512 * 0.006 + 40 * 1.2) / 1_000_000
    assert row.error == "RuntimeError"
    assert row.refused is False
    assert row.provider_called is True
    assert row.cost_usd == pytest.approx(expected)


# --- rota: cache, limite por IP e formato do 429 ---


def _client(base: Engine, llm: FakeLLM) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: base
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder(unit(0))
    app.dependency_overrides[get_llm] = lambda: llm
    return TestClient(app)


def _count_logs(engine: Engine) -> int:
    with Session(engine) as session:
        return len(session.scalars(select(AskLog)).all())


def test_cached_answer_skips_providers_and_is_not_logged_again(base: Engine) -> None:
    llm = FakeLLM(CITED)
    client = _client(base, llm)

    first = client.post("/ask", json={"question": QUESTION, "ticker": "WEGE3", "quarter": "3T26"})
    logs_after_first = _count_logs(base)
    second = client.post(
        "/ask",
        json={
            "question": "  qual a RECEITA da weg no 3T26? ",
            "ticker": "WEGE3",
            "quarter": "3T26",
        },
    )

    assert first.json()["cached"] is False
    assert second.json()["cached"] is True
    assert second.json()["answer"] == first.json()["answer"]
    assert second.json()["usage"]["input_tokens"] == 0
    assert llm.calls == 1
    assert _count_logs(base) == logs_after_first


def test_refusals_are_not_cached(base: Engine) -> None:
    llm = FakeLLM(CITED)
    client = _client(base, llm)
    body = {"question": "Qual o EBITDA do Itaú no 3T26?"}

    client.post("/ask", json=body)
    again = client.post("/ask", json=body)

    assert again.json()["cached"] is False
    assert again.json()["refusal_reason"] == "company_not_in_base"


def test_rate_limit_answers_429_with_retry_after(base: Engine) -> None:
    client = _client(base, FakeLLM(CITED))
    body = {"question": QUESTION}

    responses = [client.post("/ask", json=body) for _ in range(10)]
    blocked = client.post("/ask", json=body)

    assert all(r.status_code == 200 for r in responses)
    assert blocked.status_code == 429
    payload = blocked.json()
    assert payload["refusal_reason"] == "rate_limited"
    assert 1 <= payload["retry_after_s"] <= 600
    assert blocked.headers["Retry-After"] == str(payload["retry_after_s"])


def test_forged_forwarded_for_does_not_bypass_limit_without_trust_proxy(base: Engine) -> None:
    client = _client(base, FakeLLM(CITED))
    body = {"question": QUESTION}

    for i in range(10):
        client.post("/ask", json=body, headers={"X-Forwarded-For": f"10.0.0.{i}"})
    blocked = client.post("/ask", json=body, headers={"X-Forwarded-For": "203.0.113.99"})

    assert blocked.status_code == 429
