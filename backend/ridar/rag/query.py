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


# Máximo de lados de uma comparação. Acima disso, ficam os primeiros.
MAX_LADOS = 4


@dataclass(frozen=True)
class Lado:
    """Um lado de uma comparação: uma empresa em um trimestre (None: qualquer trimestre)."""

    ticker: str
    quarter: Quarter | None

    @property
    def rotulo(self) -> str:
        return f"{self.ticker} · {self.quarter.label}" if self.quarter else self.ticker


@dataclass(frozen=True)
class QueryFilters:
    ticker: str | None
    quarter: Quarter | None
    out_of_scope: bool
    # Empresas citadas que o cadastro não resolveu (códigos e nomes da lista da B3).
    # A checagem da base decide: se nenhuma está na base, a pergunta é recusada.
    empresas_citadas: tuple[str, ...] = ()
    # Comparação: empresas x trimestres, com dois ou mais lados. Vazio em pergunta simples.
    lados: tuple[Lado, ...] = ()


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
    return tuple(
        dict.fromkeys(t for _, tickers in _mencoes_de_nomes(question, nomes) for t in tickers)
    )


def _mencoes_de_nomes(
    question: str, nomes: Sequence[NomeEmpresa]
) -> list[tuple[int, tuple[str, ...]]]:
    """(posição, tickers) de cada nome citado, na ordem da pergunta. Um trecho que casa com
    várias ações da mesma empresa (PETR3 e PETR4) traz todas as ações."""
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
    return [(start, tuple(tickers)) for (start, _), tickers in sorted(spans.items())]


def find_quarters(question: str) -> list[Quarter]:
    """Trimestres citados, na ordem da pergunta, sem repetir."""
    achados: list[tuple[int, Quarter]] = []
    for m in _TOKEN_QUARTER_RE.finditer(question):
        achados.append((m.start(), Quarter(_year(m[2]), int(m[1]))))
    for m in _ORDINAL_QUARTER_RE.finditer(question):
        achados.append((m.start(), Quarter(int(m[2]), _ORDINALS[m[1].lower()])))
    return list(dict.fromkeys(q for _, q in sorted(achados, key=lambda a: a[0])))


def find_empresas(
    question: str, companies: list[CompanyRef], nomes: Sequence[NomeEmpresa] = ()
) -> list[str]:
    """Tickers das empresas citadas, em ordem de aparição, sem repetir.

    Cada menção é resolvida para uma ação: a da base, se alguma das ações que a menção casa
    estiver na base; senão a primeira. Assim 'Petrobras' vira PETR4 e não PETR3.
    """
    cadastro = {c.ticker for c in companies}
    folded = _fold(question)
    mencoes: list[tuple[int, tuple[str, ...]]] = []
    for company in companies:
        candidatos = [_fold(company.ticker)]
        if company.name.split():
            candidatos.append(_fold(company.name.split()[0]))
        for cand in candidatos:
            for m in re.finditer(rf"\b{re.escape(cand)}\b", folded):
                mencoes.append((m.start(), (company.ticker,)))
    mencoes.extend(_mencoes_de_nomes(question, nomes))
    for m in _TICKER_CODE_RE.finditer(question):
        if m[1] not in _NAO_SAO_EMPRESA:
            mencoes.append((m.start(), (m[1],)))
    resolvidos: list[str] = []
    for _, tickers in sorted(mencoes, key=lambda x: x[0]):
        na_base = [t for t in tickers if t in cadastro]
        escolhido = na_base[0] if na_base else tickers[0]
        if escolhido not in resolvidos:
            resolvidos.append(escolhido)
    return resolvidos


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

    Uma empresa e um trimestre (ou só uma empresa) dão o filtro de sempre: ticker e trimestre.
    Dois ou mais lados (empresas x trimestres, até MAX_LADOS) viram uma comparação: o filtro
    fica em `lados`, e ticker e trimestre ficam vazios. "Empresa da base" = empresa do cadastro
    `companies`. Lados de empresa fora da base não recusam a pergunta: a checagem da base
    (KnowledgeBase.check) decide.
    """
    fora_de_escopo = is_out_of_scope(question)
    quartos: list[Quarter | None] = (
        [parse_quarter(quarter)] if quarter else list(find_quarters(question)) or [None]
    )
    if ticker:
        empresas = [ticker.upper()]
        citadas: tuple[str, ...] = ()
    else:
        empresas = find_empresas(question, companies, nomes)
        # Todas as ações citadas (uma menção pode trazer PETR3 e PETR4), como antes.
        citadas = tuple(
            dict.fromkeys(find_ticker_codes(question) + find_company_names(question, nomes))
        )
    if not empresas:
        return QueryFilters(ticker=None, quarter=quartos[0], out_of_scope=fora_de_escopo)
    lados = [Lado(e, q) for e in empresas for q in quartos][:MAX_LADOS]
    if len(lados) == 1:
        lado = lados[0]
        if lado.ticker in {c.ticker for c in companies}:
            return QueryFilters(
                ticker=lado.ticker, quarter=lado.quarter, out_of_scope=fora_de_escopo
            )
        return QueryFilters(
            ticker=None,
            quarter=lado.quarter,
            out_of_scope=fora_de_escopo,
            empresas_citadas=citadas or (lado.ticker,),
        )
    return QueryFilters(
        ticker=None,
        quarter=None,
        out_of_scope=fora_de_escopo,
        empresas_citadas=citadas,
        lados=tuple(lados),
    )


@dataclass(frozen=True)
class KnowledgeBase:
    """O que está ingerido e pronto para busca: trimestres com documento embedado, por ticker."""

    quarters: dict[str, frozenset[Quarter]]

    def lado_presente(self, lado: Lado) -> bool:
        docs = self.quarters.get(lado.ticker)
        if not docs:
            return False
        return lado.quarter is None or lado.quarter in docs

    def situacao(self, lados: Sequence[Lado]) -> tuple[list[Lado], list[Lado]]:
        """(presentes, ausentes): lado com empresa e trimestre na base, e lado sem eles."""
        presentes = [lado for lado in lados if self.lado_presente(lado)]
        ausentes = [lado for lado in lados if not self.lado_presente(lado)]
        return presentes, ausentes

    def check(self, filters: QueryFilters) -> RefusalReason | None:
        if filters.out_of_scope:
            return "out_of_scope"
        if filters.lados:
            # Comparação: lado fora da base não recusa; recusa só se nenhum lado estiver na base.
            presentes, _ = self.situacao(filters.lados)
            if presentes:
                return None
            if any(lado.ticker in self.quarters for lado in filters.lados):
                return "quarter_not_in_base"
            return "company_not_in_base"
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
