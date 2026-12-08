"""Custo das chamadas ao DeepSeek e reserva de orçamento antes de cada chamada.

O orçamento é global e acumulado: a soma de cost_usd em ask_logs mais o que já está reservado
por chamadas em andamento não pode passar de DEEPSEEK_BUDGET_USD. A reserva usa o pior caso
(entrada estimada e saída máxima, em todas as tentativas). A entrada estimada fica maior ou
igual ao real (ver tokens_estimados), então o gasto real não ultrapassa a reserva.
"""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

PER_MILLION = 1_000_000


@dataclass(frozen=True)
class Prices:
    """USD por milhão de tokens. input: cache miss; cached: cache hit."""

    input_per_m: float
    cached_per_m: float
    output_per_m: float


def cost_usd(prices: Prices, input_tokens: int, cache_hit_tokens: int, output_tokens: int) -> float:
    """input_tokens é o total de entrada (inclui o que veio do cache, como no DeepSeek)."""
    miss = max(input_tokens - cache_hit_tokens, 0)
    return (
        miss * prices.input_per_m
        + cache_hit_tokens * prices.cached_per_m
        + output_tokens * prices.output_per_m
    ) / PER_MILLION


def worst_case_usd(
    prices: Prices, max_input_tokens: int, max_output_tokens: int, attempts: int
) -> float:
    """Custo máximo de uma pergunta que chama o modelo: todas as tentativas com o pior caso."""
    per_attempt = (
        max_input_tokens * prices.input_per_m + max_output_tokens * prices.output_per_m
    ) / PER_MILLION
    return attempts * per_attempt


class BudgetGate:
    """Reserva o pior caso de cada chamada até ela ser registrada em ask_logs.

    Single-instance: a reserva vive na memória do processo. A demo roda com uma instância.
    """

    def __init__(self, budget_usd: float) -> None:
        self.budget_usd = budget_usd
        self._lock = threading.Lock()
        self._reserved = 0.0

    @contextmanager
    def hold(self, amount_usd: float, spent_usd: Callable[[], float]) -> Iterator[bool]:
        """Yield True se a reserva coube no orçamento; a reserva é liberada ao sair do bloco.

        O bloco deve registrar o custo real em ask_logs antes de sair, para não haver janela
        em que o gasto não está nem na reserva nem no banco.
        """
        with self._lock:
            fits = spent_usd() + self._reserved + amount_usd <= self.budget_usd
            if fits:
                self._reserved += amount_usd
        try:
            yield fits
        finally:
            if fits:
                with self._lock:
                    self._reserved -= amount_usd
