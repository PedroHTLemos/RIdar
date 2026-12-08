"""Filtros da pergunta: ticker, trimestre e escopo. Funções puras, sem banco nem rede."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

RefusalReason = Literal[
    "no_relevant_context",
    "quarter_not_in_base",
    "company_not_in_base",
    "out_of_scope",
    "daily_limit",
    "budget_exhausted",
]

_TOKEN_QUARTER_RE = re.compile(r"\b([1-4])\s*[TQ]\s*(\d{4}|\d{2})\b", re.IGNORECASE)
_STRICT_QUARTER_RE = re.compile(r"([1-4])\s*[TQ]\s*(\d{4}|\d{2})", re.IGNORECASE)
_ORDINAL_QUARTER_RE = re.compile(
    r"\b(primeiro|segundo|terceiro|quarto)\s+trimestre\s+(?:de|do)\s+(\d{4})\b", re.IGNORECASE
)
_ORDINALS = {"primeiro": 1, "segundo": 2, "terceiro": 3, "quarto": 4}
# Perguntas de opinião ou recomendação: recusadas antes de qualquer chamada.
_OPINION_RE = re.compile(
    r"\b(devo|deveria|comprar|vender|recomend\w*|aconselh\w*|investir|indicaria|sugere|"
    r"sugestao|vale a pena|bom investimento|oportunidade)\b"
)


@dataclass(frozen=True)
class Quarter:
    fiscal_year: int
    fiscal_quarter: int

    @property
    def label(self) -> str:
        return f"{self.fiscal_quarter}T{self.fiscal_year % 100:02d}"


@dataclass(frozen=True)
class CompanyRef:
    ticker: str
    name: str


@dataclass(frozen=True)
class QueryFilters:
    ticker: str | None
    quarter: Quarter | None
    out_of_scope: bool


def _fold(text: str) -> str:
    """Minúsculas e sem acentos, para comparar 'Itaú' com 'itau'."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _year(raw: str) -> int:
    return int(raw) if len(raw) == 4 else 2000 + int(raw)


def parse_quarter(value: str) -> Quarter | None:
    """Trimestre de um campo de requisição: '3T26', '3Q26', '3T2026' (aceita 3Q e 3T)."""
    match = _STRICT_QUARTER_RE.fullmatch(value.strip())
    if match is None:
        return None
    return Quarter(_year(match[2]), int(match[1]))


def find_quarter(question: str) -> Quarter | None:
    """Trimestre citado na pergunta: '3T26', '3Q26' ou 'terceiro trimestre de 2026'."""
    match = _TOKEN_QUARTER_RE.search(question)
    if match is not None:
        return Quarter(_year(match[2]), int(match[1]))
    match = _ORDINAL_QUARTER_RE.search(question)
    if match is not None:
        return Quarter(int(match[2]), _ORDINALS[match[1].lower()])
    return None


def find_ticker(question: str, companies: list[CompanyRef]) -> str | None:
    """Ticker citado pelo código (WEGE3) ou pelo primeiro nome da empresa (WEG, Itaú)."""
    folded = _fold(question)
    best: tuple[int, str] | None = None
    for company in companies:
        candidates = [_fold(company.ticker)]
        first_word = _fold(company.name.split()[0]) if company.name.split() else ""
        if first_word:
            candidates.append(first_word)
        for candidate in candidates:
            match = re.search(rf"\b{re.escape(candidate)}\b", folded)
            if match and (best is None or match.start() < best[0]):
                best = (match.start(), company.ticker)
    return best[1] if best else None


def is_out_of_scope(question: str) -> bool:
    return _OPINION_RE.search(_fold(question)) is not None


def resolve_filters(
    question: str,
    *,
    ticker: str | None,
    quarter: str | None,
    companies: list[CompanyRef],
) -> QueryFilters:
    """Os campos do request têm prioridade; sem eles, o filtro sai da própria pergunta."""
    resolved_ticker = ticker.upper() if ticker else find_ticker(question, companies)
    resolved_quarter = parse_quarter(quarter) if quarter else find_quarter(question)
    return QueryFilters(
        ticker=resolved_ticker,
        quarter=resolved_quarter,
        out_of_scope=is_out_of_scope(question),
    )


@dataclass(frozen=True)
class KnowledgeBase:
    """O que está ingerido e pronto para busca: trimestres com documento embedado, por ticker."""

    quarters: dict[str, frozenset[Quarter]]

    def check(self, filters: QueryFilters) -> RefusalReason | None:
        if filters.out_of_scope:
            return "out_of_scope"
        if filters.ticker is not None:
            if filters.ticker not in self.quarters:
                return "company_not_in_base"
            available = self.quarters[filters.ticker]
        else:
            available = frozenset().union(*self.quarters.values())
        if filters.quarter is not None and filters.quarter not in available:
            return "quarter_not_in_base"
        return None
