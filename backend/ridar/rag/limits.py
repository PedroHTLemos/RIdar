"""Limitador por IP (em memória) e cache de respostas (em memória, com TTL).

Os dois são estado do processo: a demo roda com uma instância. Nenhum dos dois grava IP
em banco ou em log.
"""

import math
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable, Hashable
from dataclasses import dataclass

from ridar.rag.prompt import PROMPT_VERSION


def client_ip(peer: str | None, forwarded_for: str | None, trust_proxy: bool) -> str:
    """IP do cliente. Com trust_proxy, usa o último valor do X-Forwarded-For.

    O último valor é o que o proxy confiável anexou (no Cloud Run, o IP que a borda viu).
    Os valores anteriores vêm do próprio cliente e podem ser forjados.
    """
    if trust_proxy and forwarded_for:
        last = forwarded_for.split(",")[-1].strip()
        if last:
            return last
    return peer or "desconhecido"


class RateLimiter:
    """Até `limit` aceitações por chave em `window_s` segundos (janela deslizante)."""

    def __init__(
        self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit = limit
        self.window_s = window_s
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> int | None:
        """None se a chave pode fazer a pergunta (e ela é contada). Senão, segundos até liberar."""
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self.window_s:
                hits.popleft()
            if len(hits) >= self.limit:
                retry = math.ceil(hits[0] + self.window_s - now)
                return max(retry, 1)
            hits.append(now)
            return None


@dataclass
class _Entry[V]:
    value: V
    expires_at: float


class AnswerCache[V]:
    """Cache com teto de entradas (a mais antiga sai primeiro) e TTL."""

    def __init__(
        self, max_entries: int, ttl_s: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.max_entries = max_entries
        self.ttl_s = ttl_s
        self._clock = clock
        self._entries: OrderedDict[Hashable, _Entry[V]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: Hashable) -> V | None:
        now = self._clock()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if entry.expires_at <= now:
                del self._entries[key]
                return None
            return entry.value

    def put(self, key: Hashable, value: V) -> None:
        with self._lock:
            self._entries[key] = _Entry(value, self._clock() + self.ttl_s)
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)


def cache_key(question: str, ticker: str | None, quarter: str | None) -> tuple[str, ...]:
    """Pergunta normalizada (minúsculas, espaços colapsados) + filtros + versão do prompt."""
    normalized = " ".join(question.lower().split())
    return (normalized, ticker or "", quarter or "", PROMPT_VERSION)
