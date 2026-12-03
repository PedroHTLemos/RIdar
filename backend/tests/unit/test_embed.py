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
