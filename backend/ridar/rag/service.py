"""Fluxo do /ask: filtros, checagem da base, limites, embedding, busca, LLM, validação e registro.

Recusas antecipadas (empresa ou trimestre fora da base, fora do escopo, nenhum trecho acima
do limite, limite diário) não chamam o Gemini nem o DeepSeek.
"""

import datetime as dt
import math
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
    Lado,
    Quarter,
    QueryFilters,
    RefusalReason,
    resolve_filters,
)
from ridar.rag.search import Hit, search_chunks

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


@dataclass(frozen=True)
class LadoResultado:
    """Um lado da comparação: presente quando tem trecho acima do limiar e entrou no contexto."""

    ticker: str
    trimestre: str | None
    presente: bool

    @property
    def rotulo(self) -> str:
        return f"{self.ticker} · {self.trimestre}" if self.trimestre else self.ticker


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
    # Comparação: um item por lado. None em pergunta simples.
    lados: list[LadoResultado] | None = None
    # Estimativa de tokens de entrada usada na reserva do orçamento (0 se não chamou o modelo).
    tokens_estimados: int = 0


@dataclass(frozen=True)
class DemoGuard:
    """Limites da demo: teto diário de perguntas que chegam ao provedor e orçamento do DeepSeek."""

    daily_limit: int
    gate: BudgetGate
    prices: Prices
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
    top_k_lado: int | None = None,
    guard: DemoGuard | None = None,
    clock: Callable[[], float] = time.perf_counter,
    log_to_db: bool = True,
) -> AskOutcome:
    """Pergunta simples: uma busca com top_k. Comparação (dois ou mais lados): uma busca por lado,
    com top_k_lado trechos cada uma. Um embedding da pergunta serve a todos os lados."""
    started = clock()
    latency = Latency()
    usage = Usage()

    with Session(engine) as session:
        knowledge = load_knowledge_base(session)
        companies = load_companies(session)
    filters = resolve_filters(
        question,
        ticker=ticker,
        quarter=quarter,
        companies=companies,
        nomes=nomes_b3(),
    )
    k_lado = top_k_lado if top_k_lado is not None else top_k

    refusal = knowledge.check(filters)
    if refusal is not None:
        refused = refused_outcome(refusal)
        if filters.lados:
            refused.lados = [
                LadoResultado(lado.ticker, _trimestre(lado.quarter), False)
                for lado in filters.lados
            ]
        return _finish(
            engine,
            question,
            filters,
            llm.model,
            [],
            None,
            refused,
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
    lados_out: list[LadoResultado] | None = None
    if filters.lados:
        lados_out, grupos, retrieved, top = _buscar_por_lado(
            engine,
            vector,
            embedding_model,
            knowledge,
            filters,
            k=k_lado,
            minimo=min_similarity,
        )
        pares: list[tuple[str | None, Hit]] = [
            (lado.rotulo, hit) for lado, hits in grupos for hit in hits
        ]
        retrieval = Retrieval(
            top_k=k_lado, retrieved=retrieved, top_similarity=top, min_similarity=min_similarity
        )
        hits_log = [hit for _, hit in pares]
    else:
        with Session(engine) as session, session.begin():
            hits = search_chunks(
                session,
                query_vector=vector,
                embedding_model=embedding_model,
                filters=filters,
                k=top_k,
            )
        top = hits[0].similarity if hits else None
        # O limite vale para o 1º trecho: se a pergunta não tem trecho parecido, nem chama o LLM.
        # Passando o limite, todos os k trechos recuperados vão para o modelo.
        usable_simples = hits if top is not None and top >= min_similarity else []
        pares = [(None, hit) for hit in usable_simples]
        retrieval = Retrieval(
            top_k=top_k, retrieved=len(hits), top_similarity=top, min_similarity=min_similarity
        )
        hits_log = hits
    latency.search = _ms(t0, clock)
    usable = [hit for _, hit in pares]

    if not usable:
        return _finish(
            engine,
            question,
            filters,
            llm.model,
            hits_log,
            top,
            _com_lados(refused_outcome("no_relevant_context"), lados_out),
            latency,
            usage,
            started,
            clock,
            retrieval,
            provider_called=True,
            log_to_db=log_to_db,
            prices=guard.prices if guard else None,
        )

    excerpts = [
        Excerpt(
            n=i + 1,
            ticker=hit.ticker,
            quarter=Quarter(hit.fiscal_year, hit.fiscal_quarter).label,
            page=hit.page,
            kind=hit.kind,
            content=hit.content,
            grupo=grupo,
        )
        for i, (grupo, hit) in enumerate(pares)
    ]
    ausentes = [r.rotulo for r in lados_out or [] if not r.presente]
    messages = build_messages(question, excerpts, ausentes=ausentes)
    estimativa = tokens_estimados(messages)
    prices = guard.prices if guard is not None else None
    margin = (
        worst_case_usd(guard.prices, estimativa, MAX_OUTPUT_TOKENS, MAX_LLM_ATTEMPTS)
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
                hits_log,
                top,
                _com_lados(refused_outcome("budget_exhausted"), lados_out),
                latency,
                usage,
                started,
                clock,
                retrieval,
                provider_called=True,
                log_to_db=log_to_db,
            )
        try:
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
            outcome.lados = lados_out
            outcome.tokens_estimados = estimativa
        except Exception as exc:
            # A chamada já foi feita e pode ter sido cobrada: o gasto entra no registro mesmo assim.
            _finish(
                engine,
                question,
                filters,
                llm.model,
                hits_log,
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
            usable,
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


def _trimestre(quarter: Quarter | None) -> str | None:
    return quarter.label if quarter else None


def _com_lados(outcome: AskOutcome, lados: list[LadoResultado] | None) -> AskOutcome:
    outcome.lados = lados
    return outcome


# Tokens por caractere da entrada, com margem sobre o maior valor medido (0,52 nas rodadas
# v3-filtro-empresa e v3-comparacoes, 64 itens respondidos; ver backend/eval/calibragem.py).
TOKENS_POR_CARACTERE = 0.6


def tokens_estimados(messages: list[dict[str, str]]) -> int:
    """Estimativa da entrada que fica maior ou igual ao real: caracteres vezes 0,6. Não há teto:
    a reserva cobre o contexto inteiro, mesmo com 4 lados e 8 trechos cada."""
    return math.ceil(sum(len(m["content"]) for m in messages) * TOKENS_POR_CARACTERE)


def _buscar_por_lado(
    engine: Engine,
    vector: list[float],
    embedding_model: str,
    knowledge: KnowledgeBase,
    filters: QueryFilters,
    *,
    k: int,
    minimo: float,
) -> tuple[list[LadoResultado], list[tuple[Lado, list[Hit]]], int, float | None]:
    """Busca por lado. Lado ausente da base não busca. Lado com top-1 abaixo do limiar fica
    como ausente na resposta (presente False) e não entra no contexto."""
    lados_out: list[LadoResultado] = []
    grupos: list[tuple[Lado, list[Hit]]] = []
    retrieved = 0
    top_geral: float | None = None
    with Session(engine) as session, session.begin():
        for lado in filters.lados:
            if not knowledge.lado_presente(lado):
                lados_out.append(LadoResultado(lado.ticker, _trimestre(lado.quarter), False))
                continue
            hits = search_chunks(
                session,
                query_vector=vector,
                embedding_model=embedding_model,
                filters=QueryFilters(ticker=lado.ticker, quarter=lado.quarter, out_of_scope=False),
                k=k,
            )
            retrieved += len(hits)
            top = hits[0].similarity if hits else None
            if top is not None and (top_geral is None or top > top_geral):
                top_geral = top
            usavel = top is not None and top >= minimo
            lados_out.append(LadoResultado(lado.ticker, _trimestre(lado.quarter), usavel))
            if usavel:
                grupos.append((lado, hits))
    return lados_out, grupos, retrieved, top_geral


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
    ticker_do_registro, trimestre_do_registro = _filtros_do_registro(filters)
    with Session(engine) as session, session.begin():
        session.add(
            AskLog(
                question=question,
                ticker=ticker_do_registro,
                quarter=trimestre_do_registro,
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


def _filtros_do_registro(filters: QueryFilters) -> tuple[str | None, str | None]:
    """Em comparação, empresas e trimestres distintos, separados por vírgula, na ordem da
    pergunta (cabem nas colunas de texto de ask_logs)."""
    if not filters.lados:
        return filters.ticker, filters.quarter.label if filters.quarter else None
    tickers = ",".join(dict.fromkeys(lado.ticker for lado in filters.lados))
    trimestres = ",".join(
        dict.fromkeys(lado.quarter.label for lado in filters.lados if lado.quarter)
    )
    return tickers, trimestres or None


def _ms(since: float, clock: Callable[[], float]) -> int:
    return int((clock() - since) * 1000)
