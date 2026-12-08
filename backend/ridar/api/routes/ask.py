from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from google.genai.errors import APIError
from openai import OpenAIError
from sqlalchemy.engine import Engine

from ridar.api.deps import (
    get_answer_cache,
    get_embedder,
    get_guard,
    get_llm,
    get_rate_limiter,
)
from ridar.api.schemas import (
    AskRequest,
    AskResponse,
    CitationOut,
    LadoOut,
    LatencyOut,
    RetrievalOut,
    UsageOut,
)
from ridar.clients.deepseek import DeepSeekClient
from ridar.clients.gemini import GeminiClient
from ridar.core.config import get_settings
from ridar.core.db import get_engine
from ridar.rag.answer import ModelOutputError
from ridar.rag.limits import AnswerCache, RateLimiter, cache_key, client_ip
from ridar.rag.service import AskOutcome, DemoGuard, ask

router = APIRouter()


@router.post("/ask", response_model=AskResponse)
def ask_route(
    body: AskRequest,
    request: Request,
    engine: Annotated[Engine, Depends(get_engine)],
    embedder: Annotated[GeminiClient, Depends(get_embedder)],
    llm: Annotated[DeepSeekClient, Depends(get_llm)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    cache: Annotated[AnswerCache[AskOutcome], Depends(get_answer_cache)],
    guard: Annotated[DemoGuard, Depends(get_guard)],
) -> AskResponse | JSONResponse:
    settings = get_settings()
    # O IP só serve para o limite: não é gravado em banco nem em log.
    peer = request.client.host if request.client else None
    ip = client_ip(peer, request.headers.get("x-forwarded-for"), settings.trust_proxy)
    retry_after = limiter.check(ip)
    if retry_after is not None:
        return JSONResponse(
            status_code=429,
            content={"refusal_reason": "rate_limited", "retry_after_s": retry_after},
            headers={"Retry-After": str(retry_after)},
        )

    key = cache_key(body.question, body.ticker, body.quarter)
    cached = cache.get(key)
    if cached is not None:
        return _to_response(cached, cached=True)

    embedding_model = f"{settings.gemini_embedding_model}@{settings.embedding_dimensions}"
    try:
        outcome = ask(
            body.question,
            ticker=body.ticker,
            quarter=body.quarter,
            engine=engine,
            embedder=embedder,
            llm=llm,
            embedding_model=embedding_model,
            top_k=settings.rag_top_k,
            top_k_lado=settings.rag_top_k_lado,
            min_similarity=settings.rag_min_similarity,
            guard=guard,
        )
    except (APIError, OpenAIError, ModelOutputError) as exc:
        raise HTTPException(
            status_code=502, detail=f"falha no provedor: {type(exc).__name__}"
        ) from exc
    if outcome.cacheable:
        cache.put(key, outcome)
    return _to_response(outcome, cached=False)


def _to_response(outcome: AskOutcome, *, cached: bool) -> AskResponse:
    """Resposta do contrato. Respostas do cache não trazem uso de tokens: não geraram gasto."""
    if cached:
        usage = UsageOut(
            input_tokens=0,
            output_tokens=0,
            cache_hit_tokens=0,
            latency_ms=LatencyOut(embed=0, search=0, llm=0, total=0),
        )
    else:
        usage = UsageOut(
            input_tokens=outcome.usage.input_tokens,
            output_tokens=outcome.usage.output_tokens,
            cache_hit_tokens=outcome.usage.cache_hit_tokens,
            latency_ms=LatencyOut(**outcome.latency.as_dict()),
        )
    return AskResponse(
        answer=outcome.answer,
        refused=outcome.refused,
        refusal_reason=outcome.refusal_reason,
        citations=[
            CitationOut(
                n=c.n,
                ticker=c.ticker,
                quarter=c.quarter,
                page=c.page,
                excerpt=c.excerpt,
                source_url=c.source_url,
                unit=c.unit,
            )
            for c in outcome.citations
        ],
        usage=usage,
        lados=(
            [
                LadoOut(ticker=x.ticker, trimestre=x.trimestre, presente=x.presente)
                for x in outcome.lados
            ]
            if outcome.lados is not None
            else None
        ),
        retrieval=(
            None
            if outcome.retrieval is None
            else RetrievalOut(
                top_k=outcome.retrieval.top_k,
                retrieved=outcome.retrieval.retrieved,
                top_similarity=outcome.retrieval.top_similarity,
                min_similarity=outcome.retrieval.min_similarity,
            )
        ),
        cached=cached,
    )
