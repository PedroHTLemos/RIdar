import math

import pytest
from google.genai.errors import APIError
from tenacity import wait_none

from ridar.clients.gemini import l2_normalize
from ridar.ingest.download import IngestError
from ridar.ingest.embed import (
    DailyQuotaExhausted,
    EmbeddingService,
    RateLimiter,
    build_batches,
    describe_api_error,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeEmbeddingClient:
    def __init__(self, responses: list[object]) -> None:
        self._responses = list(responses)
        self.calls: list[list[str]] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        assert isinstance(response, list)
        return response


def _vectors(count: int) -> list[list[float]]:
    return [[1.0] + [0.0] * 1535 for _ in range(count)]


def test_l2_normalize_gives_unit_norm() -> None:
    vector = l2_normalize([3.0, 4.0])

    assert math.isclose(sum(x * x for x in vector), 1.0)
    assert vector == pytest.approx([0.6, 0.8])


def test_l2_normalize_rejects_zero_vector() -> None:
    with pytest.raises(ValueError):
        l2_normalize([0.0, 0.0])


def test_batches_respect_item_limit() -> None:
    rows = [(i, "curto") for i in range(250)]

    batches = build_batches(rows, max_items=100, max_tokens=30000)

    assert [len(b) for b in batches] == [100, 100, 50]


def test_batches_respect_token_limit() -> None:
    rows = [(i, "x" * 400) for i in range(5)]  # 100 tokens cada

    batches = build_batches(rows, max_items=100, max_tokens=250)

    assert [len(b) for b in batches] == [2, 2, 1]


def test_rpm_limit_waits_for_window() -> None:
    clock = FakeClock()
    limiter = RateLimiter(rpm=2, tpm=10_000, rpd=100, clock=clock, sleep=clock.sleep)

    limiter.acquire(1)
    limiter.acquire(1)
    limiter.acquire(1)

    assert clock.sleeps == [pytest.approx(60.0)]


def test_tpm_limit_waits_for_window() -> None:
    clock = FakeClock()
    limiter = RateLimiter(rpm=100, tpm=100, rpd=100, clock=clock, sleep=clock.sleep)

    limiter.acquire(60)
    limiter.acquire(60)

    assert clock.sleeps == [pytest.approx(60.0)]


def test_daily_quota_stops_requests() -> None:
    clock = FakeClock()
    limiter = RateLimiter(rpm=100, tpm=10_000, rpd=2, clock=clock, sleep=clock.sleep)

    limiter.acquire(1)
    limiter.acquire(1)

    with pytest.raises(DailyQuotaExhausted):
        limiter.acquire(1)


def test_embed_texts_returns_vectors_and_checks_count() -> None:
    clock = FakeClock()
    client = FakeEmbeddingClient([_vectors(2)])
    service = EmbeddingService(
        client, RateLimiter(100, 10_000, 100, clock=clock, sleep=clock.sleep), "m@1536"
    )

    vectors = service.embed_texts(["a", "b"])

    assert len(vectors) == 2
    assert client.calls == [["a", "b"]]


def test_429_is_retried_then_succeeds() -> None:
    clock = FakeClock()
    rate_error = APIError(429, {"error": {"message": "quota"}})
    client = FakeEmbeddingClient([rate_error, _vectors(1)])
    service = EmbeddingService(
        client,
        RateLimiter(100, 10_000, 100, clock=clock, sleep=clock.sleep),
        "m@1536",
        wait=wait_none(),
    )

    service.embed_texts(["a"])

    assert len(client.calls) == 2


def test_client_error_is_not_retried() -> None:
    clock = FakeClock()
    bad_request = APIError(400, {"error": {"message": "bad"}})
    client = FakeEmbeddingClient([bad_request, _vectors(1)])
    service = EmbeddingService(
        client,
        RateLimiter(100, 10_000, 100, clock=clock, sleep=clock.sleep),
        "m@1536",
        wait=wait_none(),
    )

    with pytest.raises(APIError):
        service.embed_texts(["a"])
    assert len(client.calls) == 1


def test_mismatched_response_count_is_an_ingest_error() -> None:
    clock = FakeClock()
    client = FakeEmbeddingClient([_vectors(1)])
    service = EmbeddingService(
        client, RateLimiter(100, 10_000, 100, clock=clock, sleep=clock.sleep), "m@1536"
    )

    with pytest.raises(IngestError):
        service.embed_texts(["a", "b"])


def _quota_error(quota_id: str, retry_delay: str | None = None) -> APIError:
    details: list[dict[str, object]] = [
        {
            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
            "violations": [{"quotaId": quota_id, "quotaMetric": "metric", "quotaValue": "1000"}],
        }
    ]
    if retry_delay is not None:
        details.append(
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry_delay}
        )
    body = {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "message": "quota",
            "details": details,
        }
    }
    return APIError(429, body)


class _Response:
    def __init__(self, headers: dict[str, str]) -> None:
        self.headers = headers


def test_item_mode_counts_each_item_against_rpm() -> None:
    clock = FakeClock()
    limiter = RateLimiter(rpm=4, tpm=10_000, rpd=100, clock=clock, sleep=clock.sleep)

    limiter.acquire(1, items=3)
    limiter.acquire(1, items=2)  # 3 + 2 > 4: espera a janela

    assert clock.sleeps == [pytest.approx(60.0)]


def test_request_mode_counts_the_batch_once() -> None:
    clock = FakeClock()
    limiter = RateLimiter(
        rpm=2, tpm=10_000, rpd=100, count_mode="request", clock=clock, sleep=clock.sleep
    )

    limiter.acquire(1, items=25)
    limiter.acquire(1, items=25)
    assert clock.sleeps == []
    limiter.acquire(1, items=25)  # terceira requisição na janela: espera

    assert clock.sleeps == [pytest.approx(60.0)]


def test_item_mode_counts_each_item_against_daily_quota() -> None:
    clock = FakeClock()
    limiter = RateLimiter(rpm=100, tpm=10_000, rpd=5, clock=clock, sleep=clock.sleep)

    limiter.acquire(1, items=3)
    with pytest.raises(DailyQuotaExhausted):
        limiter.acquire(1, items=3)  # 3 + 3 > 5


def test_batch_larger_than_rpm_is_rejected() -> None:
    limiter = RateLimiter(rpm=4, tpm=10_000, rpd=100)

    with pytest.raises(ValueError):
        limiter.acquire(1, items=5)


def test_default_batch_size_is_25_and_out_of_range_is_rejected() -> None:
    client = FakeEmbeddingClient([])
    limiter = RateLimiter(100, 10_000, 100)

    assert EmbeddingService(client, limiter, "m@1536").batch_size == 25
    with pytest.raises(ValueError):
        EmbeddingService(client, limiter, "m@1536", batch_size=0)
    with pytest.raises(ValueError):
        EmbeddingService(client, limiter, "m@1536", batch_size=101)


def test_429_waits_at_least_one_minute_before_retrying() -> None:
    sleeps: list[float] = []
    client = FakeEmbeddingClient([APIError(429, {"error": {"message": "q"}}), _vectors(1)])
    service = EmbeddingService(
        client,
        RateLimiter(100, 10_000, 100, sleep=lambda _: None),
        "m@1536",
        sleep=sleeps.append,
    )

    service.embed_texts(["a"])

    assert sleeps == [pytest.approx(60.0)]


def test_retry_after_header_is_respected() -> None:
    sleeps: list[float] = []
    error = APIError(429, {"error": {"message": "q"}}, response=_Response({"retry-after": "90"}))
    client = FakeEmbeddingClient([error, _vectors(1)])
    service = EmbeddingService(
        client,
        RateLimiter(100, 10_000, 100, sleep=lambda _: None),
        "m@1536",
        sleep=sleeps.append,
    )

    service.embed_texts(["a"])

    assert sleeps == [pytest.approx(90.0)]


def test_retry_delay_from_error_body_is_respected() -> None:
    sleeps: list[float] = []
    client = FakeEmbeddingClient([_quota_error("GenerateRequestsPerMinute", "75s"), _vectors(1)])
    service = EmbeddingService(
        client,
        RateLimiter(100, 10_000, 100, sleep=lambda _: None),
        "m@1536",
        sleep=sleeps.append,
    )

    service.embed_texts(["a"])

    assert sleeps == [pytest.approx(75.0)]


def test_daily_quota_error_stops_without_retrying() -> None:
    client = FakeEmbeddingClient(
        [_quota_error("GenerateRequestsPerDayPerProjectPerModel-FreeTier"), _vectors(1)]
    )
    service = EmbeddingService(
        client,
        RateLimiter(100, 10_000, 100, sleep=lambda _: None),
        "m@1536",
        wait=wait_none(),
    )

    with pytest.raises(DailyQuotaExhausted):
        service.embed_texts(["a"])
    assert len(client.calls) == 1


def test_error_summary_names_the_quota_and_redacts_key_like_text() -> None:
    error = APIError(
        429,
        {
            "error": {
                "code": 429,
                "status": "RESOURCE_EXHAUSTED",
                "message": "chave AIzaSyD0123456789abcdefghijklmnopqrstu inválida",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                        "violations": [{"quotaId": "GenerateRequestsPerMinutePerProject"}],
                    }
                ],
            }
        },
    )

    summary = describe_api_error(error)

    assert summary["code"] == 429
    assert summary["quota"][0]["quota_id"] == "GenerateRequestsPerMinutePerProject"
    assert "AIza" not in str(summary["message"])
    assert "[redigido]" in str(summary["message"])
