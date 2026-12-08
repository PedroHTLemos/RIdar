"""Filtros da pergunta: ticker, trimestre e escopo. Funções puras, sem banco nem rede."""

import re
import unicodedata
from collections.abc import Sequence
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
# Código de ação no formato da B3 (quatro letras e um ou dois dígitos), escrito em maiúsculas.
_TICKER_CODE_RE = re.compile(r"\b([A-Z]{4}\d{1,2})\b")
# Siglas com o mesmo formato que não são empresas.
_NAO_SAO_EMPRESA = frozenset({"IPCA15", "IFRS16", "IFRS17"})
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
class NomeEmpresa:
    """Uma ação da lista da B3: ticker, nomes que a pergunta pode usar e como casar cada um."""

    ticker: str
    aliases: tuple[str, ...]
    modo: str  # "nome" | "nome_no_meio" (ver backend/data/empresas_b3.yaml)


@dataclass(frozen=True)
class QueryFilters:
    ticker: str | None
    quarter: Quarter | None
    out_of_scope: bool
    # Empresas citadas que o cadastro não resolveu (códigos e nomes da lista da B3).
    # A checagem da base decide: se nenhuma está na base, a pergunta é recusada.
    empresas_citadas: tuple[str, ...] = ()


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


def find_ticker_codes(question: str) -> tuple[str, ...]:
    """Códigos de ação no formato da B3 citados na pergunta (ex.: NATU3)."""
    codes = (m[1] for m in _TICKER_CODE_RE.finditer(question))
    return tuple(dict.fromkeys(c for c in codes if c not in _NAO_SAO_EMPRESA))


def _inicio_de_frase(question: str, pos: int) -> bool:
    before = question[:pos]
    return before.strip() == "" or re.search(r"[.!?¿¡]\s*$", before) is not None


def find_company_names(question: str, nomes: Sequence[NomeEmpresa]) -> tuple[str, ...]:
    """Tickers das empresas citadas pelo nome usual, sem sobreposição (o nome mais longo ganha).

    O nome casa com a grafia da lista, com maiúscula. Em 'nome_no_meio' (palavra comum, como
    'Vale' ou 'Rumo'), o nome não pode abrir a pergunta. Ações 'excluido' não casam por nome.
    """
    candidatos: list[tuple[int, int, str]] = []
    for nome in nomes:
        for alias in nome.aliases:
            pattern = rf"(?<![\w&]){re.escape(alias)}(?![\w])"
            for m in re.finditer(pattern, question):
                if nome.modo == "nome_no_meio" and _inicio_de_frase(question, m.start()):
                    continue
                candidatos.append((m.start(), m.end(), nome.ticker))
    # Mesmo trecho pode casar com várias ações da mesma empresa (PETR3 e PETR4): todas entram.
    spans: dict[tuple[int, int], list[str]] = {}
    for start, end, ticker in sorted(candidatos, key=lambda c: (-(c[1] - c[0]), c[0])):
        sobrepoe = [sp for sp in spans if not (end <= sp[0] or start >= sp[1])]
        if not sobrepoe:
            spans[(start, end)] = [ticker]
        elif sobrepoe == [(start, end)]:
            spans[(start, end)].append(ticker)
    ordenados = sorted(spans.items())
    return tuple(dict.fromkeys(t for _, tickers in ordenados for t in tickers))


def is_out_of_scope(question: str) -> bool:
    return _OPINION_RE.search(_fold(question)) is not None


def resolve_filters(
    question: str,
    *,
    ticker: str | None,
    quarter: str | None,
    companies: list[CompanyRef],
    nomes: Sequence[NomeEmpresa] = (),
) -> QueryFilters:
    """Os campos do request têm prioridade; sem eles, o filtro sai da própria pergunta.

    "Empresa da base" = empresa do cadastro `companies`. Se a pergunta cita exatamente uma delas
    (pelo código, pelo nome ou pelo primeiro nome), o ticker do filtro é a dela. Se cita duas ou
    mais, não filtra: comparações entre empresas ficam para a etapa 9e. Empresas fora da base não
    entram nesse conjunto: a checagem da base continua recusando como antes.
    """
    resolved_quarter = parse_quarter(quarter) if quarter else find_quarter(question)
    fora_de_escopo = is_out_of_scope(question)
    if ticker:
        # O ticker do request prevalece, mesmo se a pergunta citar outra empresa.
        return QueryFilters(
            ticker=ticker.upper(),
            quarter=resolved_quarter,
            out_of_scope=fora_de_escopo,
            empresas_citadas=(),
        )
    texto = find_ticker(question, companies)
    citadas = tuple(
        dict.fromkeys(find_ticker_codes(question) + find_company_names(question, nomes))
    )
    cadastro = {c.ticker for c in companies}
    na_base = tuple(
        dict.fromkeys(t for t in ([texto] if texto else []) + list(citadas) if t in cadastro)
    )
    if len(na_base) == 1:
        return QueryFilters(
            ticker=na_base[0],
            quarter=resolved_quarter,
            out_of_scope=fora_de_escopo,
            empresas_citadas=(),
        )
    return QueryFilters(
        ticker=None,
        quarter=resolved_quarter,
        out_of_scope=fora_de_escopo,
        empresas_citadas=citadas,
    )


@dataclass(frozen=True)
class KnowledgeBase:
    """O que está ingerido e pronto para busca: trimestres com documento embedado, por ticker."""

    quarters: dict[str, frozenset[Quarter]]

    def check(self, filters: QueryFilters) -> RefusalReason | None:
        if filters.out_of_scope:
            return "out_of_scope"
        # Só recusa se nenhuma empresa citada estiver na base.
        if (
            filters.ticker is None
            and filters.empresas_citadas
            and not any(t in self.quarters for t in filters.empresas_citadas)
        ):
            return "company_not_in_base"
        if filters.ticker is not None:
            if filters.ticker not in self.quarters:
                return "company_not_in_base"
            available = self.quarters[filters.ticker]
        else:
            available = frozenset().union(*self.quarters.values())
        if filters.quarter is not None and filters.quarter not in available:
            return "quarter_not_in_base"
        return None
