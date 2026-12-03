"""Dependências da API: clientes construídos a partir das configurações."""

from fastapi import HTTPException
from pydantic import SecretStr

from ridar.clients.deepseek import DeepSeekClient
from ridar.clients.gemini import GeminiClient
from ridar.core.config import get_settings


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
