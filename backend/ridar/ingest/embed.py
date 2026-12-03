"""Embeddings em lote com controle de ritmo (RPM, TPM, RPD), retry e retomada.

A retomada é feita pelo próprio banco: só entram no lote chunks com embedding IS NULL.

Contagem: a documentação do Gemini não diz se um lote conta como uma requisição ou como uma
por item. Por isso o padrão é contar cada item no RPM e no RPD (conservador: superestima o
uso). count_mode="request" conta o lote inteiro como uma requisição.
"""

import re
import time
from collections import deque
from collections.abc import Callable, Sequence
from typing import Any, Literal, Protocol

import structlog
from google.genai.errors import APIError
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception,
    stop_after_attempt,
)
from tenacity.wait import wait_base

from ridar.db.models import Chunk
from ridar.ingest.chunking import estimate_tokens
from ridar.ingest.download import IngestError

log = structlog.get_logger(__name__)

CountMode = Literal["item", "request"]
MAX_BATCH_ITEMS = 100
DEFAULT_BATCH_SIZE = 25
FETCH_SIZE = 500
MINUTE_SECONDS = 60.0
# Espera entre tentativas: um 429 por minuto só libera depois que a janela de 60 s anda.
RATE_LIMIT_MIN_WAIT = 60.0
RATE_LIMIT_MAX_WAIT = 300.0
SERVER_MIN_WAIT = 5.0
SERVER_MAX_WAIT = 60.0

_KEY_RE = re.compile(r"AIza[0-9A-Za-z_\-]{20,}")


class DailyQuotaExhausted(IngestError):
    """Limite diário de requisições atingido. A execução para e pode ser retomada depois."""


class EmbeddingClient(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...


class RateLimiter:
    """Janela deslizante de 60 s para RPM e TPM; contador diário em memória do processo.

    Com count_mode="item" (padrão), cada texto do lote conta no RPM e no RPD. Com
    count_mode="request", o lote inteiro conta como uma requisição. O TPM sempre usa os
    tokens estimados do lote.

    O contador diário não persiste entre execuções: execuções repetidas no mesmo dia
    são contadas a partir de zero.
    """

    def __init__(
        self,
        rpm: int,
        tpm: int,
        rpd: int,
        *,
        count_mode: CountMode = "item",
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.rpm = rpm
        self.tpm = tpm
        self.rpd = rpd
        self.count_mode = count_mode
        self._clock = clock
        self._sleep = sleep
        # (instante, tokens, requisições contadas) de cada lote na janela de 60 s
        self._window: deque[tuple[float, int, int]] = deque()
        self._day_count = 0

    def cost(self, items: int) -> int:
        """Quanto um lote de `items` textos conta no RPM e no RPD."""
        return items if self.count_mode == "item" else 1

    def acquire(self, tokens: int, items: int = 1) -> None:
        cost = self.cost(items)
        if tokens > self.tpm:
            raise ValueError(f"lote com {tokens} tokens excede o TPM de {self.tpm}")
        if cost > self.rpm:
            raise ValueError(f"lote que conta {cost} no RPM excede o RPM de {self.rpm}")
        if self._day_count + cost > self.rpd:
            raise DailyQuotaExhausted(f"limite diário de {self.rpd} requisições atingido")
        while True:
            now = self._clock()
            while self._window and now - self._window[0][0] >= MINUTE_SECONDS:
                self._window.popleft()
            used_tokens = sum(tokens_used for _, tokens_used, _ in self._window)
            used_requests = sum(requests for _, _, requests in self._window)
            if used_requests + cost <= self.rpm and used_tokens + tokens <= self.tpm:
                break
            oldest = self._window[0][0]
            self._sleep(max(MINUTE_SECONDS - (now - oldest), 0.01))
        self._window.append((self._clock(), tokens, cost))
        self._day_count += cost


def build_batches(
    rows: Sequence[tuple[int, str]],
    *,
    max_items: int = MAX_BATCH_ITEMS,
    max_tokens: int,
) -> list[list[tuple[int, str]]]:
    """Agrupa (id, texto) em lotes de até max_items itens e max_tokens tokens estimados."""
    batches: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    current_tokens = 0
    for row in rows:
        tokens = estimate_tokens(row[1])
        full = len(current) >= max_items or current_tokens + tokens > max_tokens
        if current and full:
            batches.append(current)
            current, current_tokens = [], 0
        current.append(row)
        current_tokens += tokens
    if current:
        batches.append(current)
    return batches


def _is_retryable(exc: BaseException) -> bool:
    return isinstance(exc, APIError) and (exc.code == 429 or exc.code >= 500)


def _error_body(exc: APIError) -> dict[str, Any]:
    details = exc.details
    if not isinstance(details, dict):
        return {}
    error = details.get("error", details)
    return error if isinstance(error, dict) else {}


def _error_items(exc: APIError, type_suffix: str) -> list[dict[str, Any]]:
    """Itens de `error.details` cujo @type termina em type_suffix (ex.: RetryInfo)."""
    items = _error_body(exc).get("details") or []
    return [
        item
        for item in items
        if isinstance(item, dict) and str(item.get("@type", "")).endswith(type_suffix)
    ]


def _violations(exc: APIError) -> list[dict[str, Any]]:
    """Cotas estouradas, do QuotaFailure do erro 429."""
    found: list[dict[str, Any]] = []
    for item in _error_items(exc, "QuotaFailure"):
        for violation in item.get("violations") or []:
            if isinstance(violation, dict):
                found.append(violation)
    return found


def retry_after_seconds(exc: APIError) -> float | None:
    """Espera pedida pela API: header Retry-After, ou retryDelay do RetryInfo no corpo."""
    headers = getattr(getattr(exc, "response", None), "headers", None)
    if headers is not None:
        raw = headers.get("retry-after")
        if raw:
            try:
                return float(raw)
            except ValueError:
                pass
    for item in _error_items(exc, "RetryInfo"):
        delay = item.get("retryDelay")
        if isinstance(delay, str) and delay.endswith("s"):
            try:
                return float(delay[:-1])
            except ValueError:
                pass
    return None


def is_daily_quota(exc: APIError) -> bool:
    """Cota diária estourada: esperar um minuto não resolve, só o reset à meia-noite do Pacífico."""
    return any("PerDay" in str(v.get("quotaId", "")) for v in _violations(exc))


def describe_api_error(exc: APIError) -> dict[str, Any]:
    """Resumo do erro para o log: código, status, cota que estourou e espera pedida.

    O corpo do erro não traz a chave da API; mesmo assim, qualquer trecho com cara de chave
    é apagado antes de ir para o log.
    """
    message = _KEY_RE.sub("[redigido]", str(exc.message or ""))
    return {
        "code": exc.code,
        "status": exc.status,
        "message": message[:300],
        "quota": [
            {
                "quota_id": v.get("quotaId"),
                "metric": v.get("quotaMetric"),
                "limit": v.get("quotaValue"),
            }
            for v in _violations(exc)
        ],
        "retry_after_s": retry_after_seconds(exc),
    }


class _RetryWait(wait_base):
    """Espera entre tentativas. Em 429: respeita o Retry-After (ou retryDelay), com pelo menos
    60 s; sem ele, backoff exponencial de 60 s, 120 s, ... até 300 s. Em 5xx: backoff curto.
    """

    def __call__(self, retry_state: RetryCallState) -> float:
        exc = retry_state.outcome.exception() if retry_state.outcome is not None else None
        attempt = retry_state.attempt_number
        if isinstance(exc, APIError) and exc.code == 429:
            requested = retry_after_seconds(exc)
            if requested is not None:
                return float(max(requested, RATE_LIMIT_MIN_WAIT))
            return float(min(RATE_LIMIT_MIN_WAIT * 2 ** (attempt - 1), RATE_LIMIT_MAX_WAIT))
        return float(min(SERVER_MIN_WAIT * 2 ** (attempt - 1), SERVER_MAX_WAIT))


class EmbeddingService:
    def __init__(
        self,
        client: EmbeddingClient,
        limiter: RateLimiter,
        model_label: str,
        *,
        batch_size: int = DEFAULT_BATCH_SIZE,
        max_attempts: int = 5,
        wait: wait_base | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not 1 <= batch_size <= MAX_BATCH_ITEMS:
            raise ValueError(f"batch_size deve ficar entre 1 e {MAX_BATCH_ITEMS}")
        self._client = client
        self._limiter = limiter
        self.model_label = model_label
        self.batch_size = batch_size
        self._retry = Retrying(
            retry=retry_if_exception(_is_retryable),
            stop=stop_after_attempt(max_attempts),
            wait=wait or _RetryWait(),
            sleep=sleep,
            reraise=True,
        )

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embeda um lote respeitando o ritmo; repete em 429 e 5xx com espera."""
        self._limiter.acquire(sum(estimate_tokens(text) for text in texts), items=len(texts))
        vectors = self._retry(self._call_api, texts)
        if len(vectors) != len(texts):
            raise IngestError("a API devolveu número de embeddings diferente do lote")
        return vectors

    def _call_api(self, texts: list[str]) -> list[list[float]]:
        try:
            return self._client.embed_documents(texts)
        except APIError as exc:
            summary = describe_api_error(exc)
            log.warning("embedding_api_error", **summary)
            if is_daily_quota(exc):
                raise DailyQuotaExhausted(
                    f"cota diária do Gemini esgotada: {summary['quota']}"
                ) from exc
            raise

    def embed_pending(self, engine: Engine, document_id: int) -> int:
        """Embeda os chunks pendentes do documento. Devolve quantos foram gravados."""
        embedded = 0
        while True:
            with Session(engine) as session:
                rows = session.execute(
                    select(Chunk.id, Chunk.content)
                    .where(Chunk.document_id == document_id, Chunk.embedding.is_(None))
                    .order_by(Chunk.id)
                    .limit(FETCH_SIZE)
                ).all()
            if not rows:
                return embedded
            for batch in build_batches(
                [(row.id, row.content) for row in rows],
                max_items=self.batch_size,
                max_tokens=self._limiter.tpm,
            ):
                vectors = self.embed_texts([content for _, content in batch])
                with Session(engine) as session, session.begin():
                    session.execute(
                        update(Chunk),
                        [
                            {
                                "id": chunk_id,
                                "embedding": vector,
                                "embedding_model": self.model_label,
                            }
                            for (chunk_id, _), vector in zip(batch, vectors, strict=True)
                        ],
                    )
                embedded += len(batch)
