"""Regras sobre tabelas extraídas: de onde vem a unidade monetária.

Funções puras, sem o docling, para os testes rodarem no CI.
"""

import re

from ridar.ingest.blocks import UnitSource, find_unit

VARIATION_RE = re.compile(r"(AH|Δ|Var\.?)\s*%?", re.IGNORECASE)
# Colunas de cabeçalho (name_columns). Var(%) é variação horizontal, nomeada pelos dois
# períodos à esquerda. AV e Part são participação do período à esquerda, não variação.
_PCT = r"(?:\(\s*%\s*\)|%)?"
HORIZONTAL_RE = re.compile(r"Var\.?\s*" + _PCT, re.IGNORECASE)
SHARE_RE = re.compile(r"(AV|A\.V\.?|Part\.?)\s*" + _PCT, re.IGNORECASE)
AH_COLUMN_RE = re.compile(r"(AH|Δ)\s*" + _PCT, re.IGNORECASE)
PERIOD_RE = re.compile(
    r"(\d[TS]\d{2}|\d{1,2}M\d{2}|[a-z]{3}[/-]\d{2}|\d{2}\.\d{2}\.\d{4})", re.IGNORECASE
)


def resolve_unit(
    *,
    page: int,
    caption: str | None,
    header_text: str,
    preceding: str | None,
    page_unit: str | None,
    document_unit: tuple[str, int] | None,
) -> tuple[str, UnitSource, int | None] | None:
    """Unidade da tabela e a origem dela, na ordem:

    1. legenda ou cabeçalho da própria tabela;
    2. texto logo acima da tabela, na mesma página;
    3. qualquer declaração de unidade na mesma página (page_unit);
    4. a primeira declaração de unidade do documento (document_unit = (unidade, página)).

    Devolve (unidade, origem, página da declaração), ou None se nada for encontrado.
    """
    unit = find_unit(caption) or find_unit(header_text)
    if unit:
        return unit, "table", None
    unit = find_unit(preceding)
    if unit:
        return unit, "above", page
    if page_unit:
        return page_unit, "page", page
    if document_unit:
        return document_unit[0], "document", document_unit[1]
    return None


def is_variation(name: str) -> bool:
    return VARIATION_RE.fullmatch(name.strip()) is not None


def name_variations(names: list[str]) -> list[str]:
    """Nomeia as variações (AH%, Δ%, Var.%) pelas duas colunas ou linhas de período anteriores.

    Uma variação compara o último período antes dela com o penúltimo, ex.: "AH% 3T26 vs 2T26".
    Se só há um período antes (ex.: "3T25" em "3T26 | 2T26 | AH% | 3T25 | AH%"), compara
    com o primeiro período da tabela: "AH% 3T26 vs 3T25". Sem período antes, o nome fica igual.
    """
    first = next((i for i, name in enumerate(names) if not is_variation(name)), None)
    named = list(names)
    run: list[int] = []  # períodos consecutivos logo antes da posição atual
    for i, name in enumerate(names):
        if not is_variation(name):
            run.append(i)
            continue
        if run and first is not None:
            base = run[-2] if len(run) >= 2 else first
            current = run[-1]
            if base != current:
                named[i] = f"{name} {names[base]} vs {names[current]}"
        run = []
    return named


def _column_kind(name: str) -> str | None:
    name = name.strip()
    if HORIZONTAL_RE.fullmatch(name):
        return "horizontal"
    if SHARE_RE.fullmatch(name):
        return "share"
    if AH_COLUMN_RE.fullmatch(name):
        return "ah"
    return None


def _looks_like_period(name: str) -> bool:
    return PERIOD_RE.match(name.strip()) is not None


def name_columns(names: list[str]) -> list[str]:
    """Nomes das colunas de valor, com as variações e participações nomeadas pelo período.

    - AH%, Δ%: como name_variations (período anterior vs penúltimo).
    - Var(%), Var.(%), Var %: "Var% <penúltimo> vs <último>" dos dois períodos à esquerda.
    - AV%, A.V.(%), Part(%): "AV% <período à esquerda>" (participação, não variação).
    Se os períodos à esquerda não forem identificados com segurança, o nome original fica.
    """
    named = list(names)
    first = next((i for i, name in enumerate(names) if _column_kind(name) is None), None)
    run: list[int] = []  # colunas de período consecutivas logo antes da posição atual
    for i, name in enumerate(names):
        kind = _column_kind(name)
        if kind is None:
            run.append(i)
            continue
        if kind == "ah" and run and first is not None:
            base = run[-2] if len(run) >= 2 else first
            current = run[-1]
            if base != current:
                named[i] = f"{name.strip()} {names[base]} vs {names[current]}"
        elif kind == "horizontal" and len(run) >= 2:
            left, right = names[run[-2]], names[run[-1]]
            if _looks_like_period(left) and _looks_like_period(right):
                named[i] = f"Var% {left} vs {right}"
        elif kind == "share" and run and _looks_like_period(names[run[-1]]):
            prefix = "Part" if name.strip().lower().startswith("part") else "AV"
            named[i] = f"{prefix}% {names[run[-1]]}"
        run = []
    return named


def shape_table(header: list[str], rows: list[list[str]]) -> tuple[list[str], list[list[str]]]:
    """Cabeçalhos só das colunas de valor e linhas com o rótulo na posição 0.

    A primeira coluna é o rótulo de cada linha: o nome dela não entra em "Colunas".
    Colunas de valor sem nome ganham "coluna n". Variações ganham o nome do período.
    """
    value_headers = [header[i] or f"coluna {i + 1}" for i in range(1, len(header))]
    labels = name_variations([row[0] if row else "" for row in rows])
    shaped = [[label, *row[1:]] for label, row in zip(labels, rows, strict=True)]
    return name_columns(value_headers), shaped
