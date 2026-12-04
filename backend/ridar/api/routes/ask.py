from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from google.genai.errors import APIError
from openai import OpenAIError
from sqlalchemy.engine import Engine

from ridar.api.deps import get_embedder, get_llm
from ridar.api.schemas import (
    AskRequest,
    AskResponse,
    CitationOut,
    LatencyOut,
    RetrievalOut,
    UsageOut,
)
from ridar.clients.deepseek import DeepSeekClient
from ridar.clients.gemini import GeminiClient
from ridar.core.config import get_settings
from ridar.core.db import get_engine
from ridar.rag.answer import ModelOutputError
from ridar.rag.service import ask

router = APIRouter()


@router.post("/ask", response_model=AskResponse)
def ask_route(
    body: AskRequest,
    engine: Annotated[Engine, Depends(get_engine)],
    embedder: Annotated[GeminiClient, Depends(get_embedder)],
    llm: Annotated[DeepSeekClient, Depends(get_llm)],
) -> AskResponse:
    settings = get_settings()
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
            min_similarity=settings.rag_min_similarity,
        )
    except (APIError, OpenAIError, ModelOutputError) as exc:
        raise HTTPException(
            status_code=502, detail=f"falha no provedor: {type(exc).__name__}"
        ) from exc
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
        usage=UsageOut(
            input_tokens=outcome.usage.input_tokens,
            output_tokens=outcome.usage.output_tokens,
            cache_hit_tokens=outcome.usage.cache_hit_tokens,
            latency_ms=LatencyOut(**outcome.latency.as_dict()),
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
    )
