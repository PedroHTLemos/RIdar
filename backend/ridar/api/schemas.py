"""Contrato do POST /ask."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ridar.rag.query import parse_quarter


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    ticker: str | None = None
    quarter: str | None = Field(default=None, examples=["3T26", "3Q26"])

    @field_validator("ticker")
    @classmethod
    def _clean_ticker(cls, value: str | None) -> str | None:
        cleaned = (value or "").strip().upper()
        return cleaned or None

    @field_validator("quarter")
    @classmethod
    def _check_quarter(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        if parse_quarter(value) is None:
            raise ValueError("trimestre deve estar no formato 3T26 ou 3Q26")
        return value.strip()


class CitationOut(BaseModel):
    n: int
    ticker: str
    quarter: str
    page: int
    excerpt: str = Field(max_length=802)
    source_url: str
    unit: str | None = None


class LatencyOut(BaseModel):
    embed: int
    search: int
    llm: int
    total: int


class UsageOut(BaseModel):
    input_tokens: int
    output_tokens: int
    cache_hit_tokens: int
    latency_ms: LatencyOut


class RetrievalOut(BaseModel):
    """Medidas da busca vetorial. Ausente quando a pergunta foi recusada antes dela."""

    top_k: int
    retrieved: int
    top_similarity: float | None
    min_similarity: float


class LadoOut(BaseModel):
    """Um lado da comparação (empresa x trimestre). presente False: sem trecho na base."""

    ticker: str
    trimestre: str | None
    presente: bool


class AskResponse(BaseModel):
    answer: str | None
    refused: bool
    refusal_reason: (
        Literal[
            "no_relevant_context",
            "quarter_not_in_base",
            "company_not_in_base",
            "out_of_scope",
            "daily_limit",
            "budget_exhausted",
        ]
        | None
    )
    citations: list[CitationOut]
    usage: UsageOut
    retrieval: RetrievalOut | None = None
    cached: bool = False
    # Só em comparação (dois ou mais lados). Null em pergunta simples.
    lados: list[LadoOut] | None = None


class CompanyOut(BaseModel):
    """Empresa com os trimestres já embedados na base (GET /catalog)."""

    ticker: str
    name: str
    quarters: list[str]
