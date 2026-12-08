"""Fluxo do /ask: filtros, checagem da base, limites, embedding, busca, LLM, validação e registro.

Recusas antecipadas (empresa ou trimestre fora da base, fora do escopo, nenhum trecho acima
do limite, limite diário) não chamam o Gemini nem o DeepSeek.
"""

import datetime as dt
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import Protocol
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from ridar.clients.deepseek import MAX_OUTPUT_TOKENS, LLMReply
from ridar.db.models import AskLog, Company, Document
from ridar.rag.answer import ModelOutputError, Verdict, parse_model_reply, validate
from ridar.rag.budget import BudgetGate, Prices, cost_usd, worst_case_usd
from ridar.rag.empresas import nomes_b3
from ridar.rag.excerpt import build_excerpt, chunk_unit
from ridar.rag.prompt import PROMPT_VERSION, Excerpt, build_messages
from ridar.rag.query import (
    CompanyRef,
    KnowledgeBase,
    Quarter,
    QueryFilters,
    RefusalReason,
    resolve_filters,
)
from ridar.rag.search import ConfigBusca, Hit, buscar_trechos

log = structlog.get_logger(__name__)

MAX_LLM_ATTEMPTS = 2
REFUSAL_MESSAGES: dict[RefusalReason, str] = {
    "company_not_in_base": "Ainda não tenho releases dessa empresa na base.",
    "quarter_not_in_base": "Ainda não tenho o release desse trimestre na base.",
    "out_of_scope": (
        "Não dou opinião nem recomendação de investimento. Posso responder perguntas sobre "
        "os números divulgados nos releases."
    ),
    "no_relevant_context": "Não encontrei essa informação nos releases disponíveis.",
    "daily_limit": "A demo atingiu o limite de perguntas de hoje. Volte amanhã.",
    "budget_exhausted": "A demo atingiu o orçamento de uso. Veja o código no GitHub.",
}


class QueryEmbedder(Protocol):
    def embed_query(self, text: str) -> list[float]: ...


class ChatModel(Protocol):
    model: str

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply: ...


@dataclass(frozen=True)
class Citation:
    n: int
    ticker: str
    quarter: str
    page: int
    excerpt: str
    source_url: str
    unit: str | None = None


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_hit_tokens: int = 0


@dataclass
class Latency:
    embed: int = 0
    search: int = 0
    llm: int = 0
    total: int = 0

    def as_dict(self) -> dict[str, int]:
        return {"embed": self.embed, "search": self.search, "llm": self.llm, "total": self.total}


@dataclass(frozen=True)
class Retrieval:
    """O que a busca produziu. Ausente quando a pergunta foi recusada antes da busca."""

    top_k: int
    retrieved: int
    top_similarity: float | None
    min_similarity: float


@dataclass
class AskOutcome:
    answer: str | None
    refused: bool
    refusal_reason: RefusalReason | None
    citations: list[Citation]
    usage: Usage = field(default_factory=Usage)
    latency: Latency = field(default_factory=Latency)
    retrieval: Retrieval | None = None
    # Trechos recuperados, na ordem da busca. Vazio nas recusas antecipadas (sem busca).
    hits: list[Hit] = field(default_factory=list)
    # True quando o modelo respondeu (ou recusou) de fato. Recusas antecipadas não entram no cache.
    cacheable: bool = False


@dataclass(frozen=True)
class DemoGuard:
    """Limites da demo: teto diário de perguntas que chegam ao provedor e orçamento do DeepSeek."""

    daily_limit: int
    gate: BudgetGate
    prices: Prices
    max_input_tokens: int
    timezone: str = "America/Sao_Paulo"


def load_knowledge_base(session: Session) -> KnowledgeBase:
    rows = session.execute(
        select(Document.ticker, Document.fiscal_year, Document.fiscal_quarter).where(
            Document.status == "embedded"
        )
    ).all()
    quarters: dict[str, set[Quarter]] = {}
    for row in rows:
        quarters.setdefault(row.ticker, set()).add(Quarter(row.fiscal_year, row.fiscal_quarter))
    return KnowledgeBase({ticker: frozenset(qs) for ticker, qs in quarters.items()})


def load_companies(session: Session) -> list[CompanyRef]:
    rows = session.execute(select(Company.ticker, Company.name)).all()
    return [CompanyRef(ticker=row.ticker, name=row.name) for row in rows]


def calls_today(engine: Engine, timezone: str) -> int:
    """Perguntas de hoje (fuso da demo) que chegaram a chamar o embedding ou o LLM."""
    now = dt.datetime.now(ZoneInfo(timezone))
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    with Session(engine) as session:
        return int(
            session.execute(
                select(func.count())
                .select_from(AskLog)
                .where(AskLog.created_at >= start, AskLog.provider_called.is_(True))
            ).scalar_one()
        )


def spent_usd(engine: Engine) -> float:
    """Gasto acumulado no DeepSeek, somado de ask_logs (inclui chamadas que falharam)."""
    with Session(engine) as session:
        return float(
            session.execute(select(func.coalesce(func.sum(AskLog.cost_usd), 0.0))).scalar_one()
        )


def ask(
    question: str,
    *,
    ticker: str | None,
    quarter: str | None,
    engine: Engine,
    embedder: QueryEmbedder,
    llm: ChatModel,
    embedding_model: str,
    top_k: int,
    min_similarity: float,
    guard: DemoGuard | None = None,
    clock: Callable[[], float] = time.perf_counter,
    log_to_db: bool = True,
    busca: ConfigBusca | None = None,
) -> AskOutcome:
    started = clock()
    latency = Latency()
    usage = Usage()

    with Session(engine) as session:
        knowledge = load_knowledge_base(session)
        companies = load_companies(session)
    nomes = nomes_b3()
    filters = resolve_filters(
        question,
        ticker=ticker,
        quarter=quarter,
        companies=companies,
        nomes=nomes,
    )

    refusal = knowledge.check(filters)
    if refusal is not None:
        return _finish(
            engine,
            question,
            filters,
            llm.model,
            [],
            None,
            refused_outcome(refusal),
            latency,
            usage,
            started,
            clock,
            None,
            provider_called=False,
            log_to_db=log_to_db,
        )

    if guard is not None and calls_today(engine, guard.timezone) >= guard.daily_limit:
        return _finish(
            engine,
            question,
            filters,
            llm.model,
            [],
            None,
            refused_outcome("daily_limit"),
            latency,
            usage,
            started,
            clock,
            None,
            provider_called=False,
            log_to_db=log_to_db,
        )

    t0 = clock()
    vector = embedder.embed_query(question)
    latency.embed = _ms(t0, clock)

    t0 = clock()
    with Session(engine) as session, session.begin():
        resultado = buscar_trechos(
            session,
            query_vector=vector,
            pergunta=question,
            nomes=nomes,
            embedding_model=embedding_model,
            filters=filters,
            k=top_k,
            config=busca or ConfigBusca(),
        )
    latency.search = _ms(t0, clock)
    hits = resultado.hits
    # A recusa usa só a similaridade vetorial do 1º trecho, em qualquer modo de busca.
    top = resultado.similaridade_topo

    # O limite vale para o 1º trecho: se a pergunta não tem trecho parecido, nem chama o LLM.
    # Passando o limite, todos os k trechos recuperados vão para o modelo.
    usable = hits if top is not None and top >= min_similarity else []
    if not usable:
        retrieval = Retrieval(
            top_k=top_k,
            retrieved=len(hits),
            top_similarity=top,
            min_similarity=min_similarity,
        )
        return _finish(
            engine,
            question,
            filters,
            llm.model,
            hits,
            top,
            refused_outcome("no_relevant_context"),
            latency,
            usage,
            started,
            clock,
            retrieval,
            provider_called=True,
            log_to_db=log_to_db,
            prices=guard.prices if guard else None,
        )

    retrieval = Retrieval(
        top_k=top_k,
        retrieved=len(hits),
        top_similarity=top,
        min_similarity=min_similarity,
    )
    prices = guard.prices if guard is not None else None
    margin = (
        worst_case_usd(guard.prices, guard.max_input_tokens, MAX_OUTPUT_TOKENS, MAX_LLM_ATTEMPTS)
        if guard is not None
        else 0.0
    )
    hold: AbstractContextManager[bool] = (
        guard.gate.hold(margin, lambda: spent_usd(engine))
        if guard is not None
        else nullcontext(True)
    )
    with hold as fits:
        if not fits:
            return _finish(
                engine,
                question,
                filters,
                llm.model,
                hits,
                top,
                refused_outcome("budget_exhausted"),
                latency,
                usage,
                started,
                clock,
                retrieval,
                provider_called=True,
                log_to_db=log_to_db,
            )
        try:
            excerpts = [
                Excerpt(
                    n=i + 1,
                    ticker=hit.ticker,
                    quarter=Quarter(hit.fiscal_year, hit.fiscal_quarter).label,
                    page=hit.page,
                    kind=hit.kind,
                    content=hit.content,
                )
                for i, hit in enumerate(usable)
            ]
            messages = build_messages(question, excerpts)

            t0 = clock()
            verdict = _ask_model(llm, messages, set(range(1, len(usable) + 1)), usage)
            latency.llm = _ms(t0, clock)

            citations = [
                Citation(
                    n=n,
                    ticker=usable[n - 1].ticker,
                    quarter=Quarter(usable[n - 1].fiscal_year, usable[n - 1].fiscal_quarter).label,
                    page=usable[n - 1].page,
                    excerpt=build_excerpt(usable[n - 1].content, verdict.answer or "", n),
                    source_url=f"{usable[n - 1].source_url or ''}#page={usable[n - 1].page}",
                    unit=chunk_unit(usable[n - 1].content),
                )
                for n in verdict.cited
            ]
            outcome = AskOutcome(
                answer=verdict.answer
                if not verdict.refused
                else (
                    verdict.answer
                    or REFUSAL_MESSAGES[verdict.refusal_reason or "no_relevant_context"]
                ),
                refused=verdict.refused,
                refusal_reason=verdict.refusal_reason,
                citations=citations,
                cacheable=True,
            )
        except Exception as exc:
            # A chamada já foi feita e pode ter sido cobrada: o gasto entra no registro mesmo assim.
            _finish(
                engine,
                question,
                filters,
                llm.model,
                hits,
                top,
                AskOutcome(answer=None, refused=False, refusal_reason=None, citations=[]),
                latency,
                usage,
                started,
                clock,
                retrieval,
                provider_called=True,
                log_to_db=log_to_db,
                prices=prices,
                error=type(exc).__name__,
            )
            raise

        return _finish(
            engine,
            question,
            filters,
            llm.model,
            hits,
            top,
            outcome,
            latency,
            usage,
            started,
            clock,
            retrieval,
            provider_called=True,
            log_to_db=log_to_db,
            prices=prices,
        )


def refused_outcome(reason: RefusalReason) -> AskOutcome:
    return AskOutcome(
        answer=REFUSAL_MESSAGES[reason], refused=True, refusal_reason=reason, citations=[]
    )


def _ask_model(
    llm: ChatModel,
    messages: list[dict[str, str]],
    excerpt_numbers: set[int],
    usage: Usage,
) -> Verdict:
    """Chama o modelo; resposta vazia (possível no modo JSON do DeepSeek) é repetida uma vez."""
    for _attempt in range(MAX_LLM_ATTEMPTS):
        reply = llm.complete_json(messages)
        usage.input_tokens += reply.input_tokens
        usage.output_tokens += reply.output_tokens
        usage.cache_hit_tokens += reply.cache_hit_tokens
        if reply.content.strip():
            return validate(parse_model_reply(reply.content), excerpt_numbers)
    raise ModelOutputError("o modelo devolveu resposta vazia")


def _finish(
    engine: Engine,
    question: str,
    filters: QueryFilters,
    model: str,
    hits: list[Hit],
    top: float | None,
    outcome: AskOutcome,
    latency: Latency,
    usage: Usage,
    started: float,
    clock: Callable[[], float],
    retrieval: Retrieval | None,
    *,
    provider_called: bool,
    log_to_db: bool,
    prices: Prices | None = None,
    error: str | None = None,
) -> AskOutcome:
    outcome.usage = usage
    outcome.hits = hits
    latency.total = _ms(started, clock)
    outcome.latency = latency
    outcome.retrieval = retrieval
    cost = (
        cost_usd(prices, usage.input_tokens, usage.cache_hit_tokens, usage.output_tokens)
        if prices is not None
        else 0.0
    )
    if not log_to_db:
        return outcome
    with Session(engine) as session, session.begin():
        session.add(
            AskLog(
                question=question,
                ticker=filters.ticker,
                quarter=filters.quarter.label if filters.quarter else None,
                refused=outcome.refused,
                refusal_reason=outcome.refusal_reason,
                top_similarity=top,
                retrieved_chunk_ids=[hit.chunk_id for hit in hits],
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_hit_tokens=usage.cache_hit_tokens,
                cost_usd=cost,
                provider_called=provider_called,
                error=error,
                latency_ms=latency.as_dict(),
                model=model,
                prompt_version=PROMPT_VERSION,
            )
        )
    log.info(
        "ask",
        refused=outcome.refused,
        refusal_reason=outcome.refusal_reason,
        top_similarity=top,
        total_ms=latency.total,
        error=error,
    )
    return outcome


def _ms(since: float, clock: Callable[[], float]) -> int:
    return int((clock() - since) * 1000)
