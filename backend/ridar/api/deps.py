"""Dependências da API: clientes construídos a partir das configurações."""

from functools import lru_cache

from fastapi import HTTPException
from pydantic import SecretStr

from ridar.clients.deepseek import DeepSeekClient
from ridar.clients.gemini import GeminiClient
from ridar.core.config import get_settings
from ridar.rag.budget import BudgetGate, Prices
from ridar.rag.limits import AnswerCache, RateLimiter
from ridar.rag.service import AskOutcome, DemoGuard


def _key(value: SecretStr | None) -> str | None:
    """Chave vazia conta como ausente."""
    if value is None or not value.get_secret_value().strip():
        return None
    return value.get_secret_value()


def get_embedder() -> GeminiClient:
    settings = get_settings()
    api_key = _key(settings.gemini_api_key)
    if api_key is None:
        raise HTTPException(status_code=503, detail="embeddings indisponíveis: sem chave do Gemini")
    return GeminiClient(
        api_key=api_key,
        model=settings.gemini_embedding_model,
        dimensions=settings.embedding_dimensions,
    )


def get_llm() -> DeepSeekClient:
    settings = get_settings()
    api_key = _key(settings.deepseek_api_key)
    if api_key is None:
        raise HTTPException(status_code=503, detail="geração indisponível: sem chave do DeepSeek")
    return DeepSeekClient(
        api_key=api_key,
        base_url=settings.deepseek_base_url,
        model=settings.deepseek_model,
    )


@lru_cache
def get_rate_limiter() -> RateLimiter:
    """Limitador por IP do processo (a demo roda com uma instância)."""
    settings = get_settings()
    return RateLimiter(limit=settings.rate_limit_per_ip, window_s=settings.rate_limit_window_s)


@lru_cache
def get_budget_gate() -> BudgetGate:
    return BudgetGate(get_settings().deepseek_budget_usd)


@lru_cache
def get_answer_cache() -> AnswerCache[AskOutcome]:
    settings = get_settings()
    return AnswerCache(max_entries=settings.cache_max, ttl_s=settings.cache_ttl_s)


def get_guard() -> DemoGuard:
    """Limites da demo a partir das configurações; o orçamento é o do processo."""
    settings = get_settings()
    return DemoGuard(
        daily_limit=settings.daily_ask_limit,
        gate=get_budget_gate(),
        prices=Prices(
            input_per_m=settings.deepseek_price_input_per_m,
            cached_per_m=settings.deepseek_price_input_cached_per_m,
            output_per_m=settings.deepseek_price_output_per_m,
        ),
        max_input_tokens=settings.deepseek_max_context_tokens,
    )
