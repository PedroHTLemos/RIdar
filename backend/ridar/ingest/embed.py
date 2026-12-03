"""Embeddings em lote com controle de ritmo (RPM, TPM, RPD), retry e retomada.

A retomada é feita pelo próprio banco: só entram no lote chunks com embedding IS NULL.
"""

import time
from collections import deque
from collections.abc import Callable, Sequence
from typing import Protocol

from google.genai.errors import APIError
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session
from tenacity import (
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)
from tenacity.wait import wait_base

from ridar.db.models import Chunk
from ridar.ingest.chunking import estimate_tokens
from ridar.ingest.download import IngestError

MAX_BATCH_ITEMS = 100
FETCH_SIZE = 500
MINUTE_SECONDS = 60.0


class DailyQuotaExhausted(IngestError):
    """Limite diário de requisições atingido. A execução para e pode ser retomada depois."""


class EmbeddingClient(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...


class RateLimiter:
    """Janela deslizante de 60 s para RPM e TPM; contador diário em memória do processo.

    O contador diário não persiste entre execuções: execuções repetidas no mesmo dia
    são contadas a partir de zero. Para o volume atual, é uma folga suficiente.
    """

    def __init__(
        self,
        rpm: int,
        tpm: int,
        rpd: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.rpm = rpm
        self.tpm = tpm
        self.rpd = rpd
        self._clock = clock
        self._sleep = sleep
        self._window: deque[tuple[float, int]] = deque()
        self._day_count = 0

    def acquire(self, tokens: int) -> None:
        if tokens > self.tpm:
            raise ValueError(f"lote com {tokens} tokens excede o TPM de {self.tpm}")
        if self._day_count >= self.rpd:
            raise DailyQuotaExhausted(f"limite diário de {self.rpd} requisições atingido")
        while True:
            now = self._clock()
            while self._window and now - self._window[0][0] >= MINUTE_SECONDS:
                self._window.popleft()
            used = sum(count for _, count in self._window)
            if len(self._window) < self.rpm and used + tokens <= self.tpm:
                break
            oldest = self._window[0][0]
            self._sleep(max(MINUTE_SECONDS - (now - oldest), 0.01))
        self._window.append((self._clock(), tokens))
        self._day_count += 1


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


class EmbeddingService:
    def __init__(
        self,
        client: EmbeddingClient,
        limiter: RateLimiter,
        model_label: str,
        *,
        max_attempts: int = 5,
        wait: wait_base | None = None,
    ) -> None:
        self._client = client
        self._limiter = limiter
        self.model_label = model_label
        self._retry = Retrying(
            retry=retry_if_exception(_is_retryable),
            stop=stop_after_attempt(max_attempts),
            # 429 por minuto só libera quando a janela de 60 s anda: a espera precisa cobri-la.
            wait=wait or wait_exponential(multiplier=20, min=20, max=90),
            reraise=True,
        )

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embeda um lote respeitando o ritmo; repete em 429 e 5xx com backoff."""
        self._limiter.acquire(sum(estimate_tokens(text) for text in texts))
        vectors = self._retry(self._client.embed_documents, texts)
        if len(vectors) != len(texts):
            raise IngestError("a API devolveu número de embeddings diferente do lote")
        return vectors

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
                [(row.id, row.content) for row in rows], max_tokens=self._limiter.tpm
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
