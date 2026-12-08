import pytest

from ridar.rag.query import (
    CompanyRef,
    KnowledgeBase,
    Quarter,
    find_quarter,
    find_ticker,
    is_out_of_scope,
    parse_quarter,
    resolve_filters,
)

COMPANIES = [
    CompanyRef("WEGE3", "WEG S.A."),
    CompanyRef("ITUB4", "Itaú Unibanco Holding S.A."),
    CompanyRef("PETR4", "Petróleo Brasileiro S.A."),
]
WEG_3T26 = Quarter(2026, 3)
BASE = KnowledgeBase(quarters={"WEGE3": frozenset({Quarter(2026, 2), WEG_3T26})})


@pytest.mark.parametrize("raw", ["3T26", "3Q26", "3t26", "3T2026", "3Q2026"])
def test_request_quarter_is_normalized(raw: str) -> None:
    assert parse_quarter(raw) == WEG_3T26


@pytest.mark.parametrize("raw", ["5T26", "3X26", "2026", "3T", "3T26 extra"])
def test_invalid_request_quarter_is_rejected(raw: str) -> None:
    assert parse_quarter(raw) is None


@pytest.mark.parametrize(
    "question",
    [
        "Qual a receita da WEG no 3T26?",
        "Qual a receita da WEG no 3Q26?",
        "Qual a receita da WEG no terceiro trimestre de 2026?",
    ],
)
def test_quarter_is_found_in_question(question: str) -> None:
    assert find_quarter(question) == WEG_3T26


def test_two_digit_year_in_question() -> None:
    assert find_quarter("receita no 1T20") == Quarter(2020, 1)


def test_no_quarter_in_question() -> None:
    assert find_quarter("Qual o número de funcionários da WEG?") is None


def test_ticker_by_code_or_first_word_of_name_ignoring_accents() -> None:
    assert find_ticker("Qual a receita da WEG?", COMPANIES) == "WEGE3"
    assert find_ticker("e a WEGE3 no trimestre?", COMPANIES) == "WEGE3"
    assert find_ticker("Qual o EBITDA do Itau?", COMPANIES) == "ITUB4"
    assert find_ticker("Qual o EBITDA do Itaú?", COMPANIES) == "ITUB4"


def test_ticker_not_found() -> None:
    assert find_ticker("Qual a receita da Vale?", COMPANIES) is None


def test_ticker_is_not_matched_inside_another_word() -> None:
    assert find_ticker("o weggiano falou", COMPANIES) is None


@pytest.mark.parametrize(
    "question",
    ["Devo comprar ações da WEG?", "Vale a pena investir na WEG?", "Recomenda WEG?"],
)
def test_opinion_questions_are_out_of_scope(question: str) -> None:
    assert is_out_of_scope(question)


def test_factual_question_is_in_scope() -> None:
    assert not is_out_of_scope("Qual a margem EBITDA da WEG no 3T26?")


def test_request_fields_take_precedence_over_the_question() -> None:
    filters = resolve_filters(
        "Qual a receita do Itaú no 1T20?",
        ticker="wege3",
        quarter="3Q26",
        companies=COMPANIES,
    )

    assert (filters.ticker, filters.quarter) == ("WEGE3", WEG_3T26)


def test_filters_come_from_question_when_request_is_empty() -> None:
    filters = resolve_filters(
        "Qual a receita da WEG no 3T26?", ticker=None, quarter=None, companies=COMPANIES
    )

    assert (filters.ticker, filters.quarter, filters.out_of_scope) == ("WEGE3", WEG_3T26, False)


def test_check_refuses_company_outside_the_base() -> None:
    filters = resolve_filters(
        "Qual o EBITDA do Itaú no 3T26?", ticker=None, quarter=None, companies=COMPANIES
    )

    assert BASE.check(filters) == "company_not_in_base"


def test_check_refuses_quarter_outside_the_base() -> None:
    filters = resolve_filters(
        "Qual a receita da WEG no 1T20?", ticker=None, quarter=None, companies=COMPANIES
    )

    assert BASE.check(filters) == "quarter_not_in_base"


def test_check_refuses_opinion_before_company_or_quarter() -> None:
    filters = resolve_filters(
        "Devo comprar ações do Itaú no 1T20?", ticker=None, quarter=None, companies=COMPANIES
    )

    assert BASE.check(filters) == "out_of_scope"


def test_check_accepts_known_company_and_quarter_or_missing_quarter() -> None:
    known = resolve_filters(
        "Qual a receita da WEG no 3T26?", ticker=None, quarter=None, companies=COMPANIES
    )
    no_quarter = resolve_filters(
        "Qual o número de funcionários da WEG?", ticker=None, quarter=None, companies=COMPANIES
    )

    assert BASE.check(known) is None
    assert BASE.check(no_quarter) is None


def test_ticker_code_outside_the_companies_list_is_refused_before_search() -> None:
    filtros = resolve_filters(
        "Qual o lucro líquido da NATU3 no 3T26?", ticker=None, quarter=None, companies=COMPANIES
    )
    assert filtros.empresa_desconhecida is True
    assert BASE.check(filtros) == "company_not_in_base"


def test_known_ticker_code_is_not_refused_as_unknown() -> None:
    filtros = resolve_filters(
        "Qual a receita da WEGE3 no 3T26?", ticker=None, quarter=None, companies=COMPANIES
    )
    assert filtros.ticker == "WEGE3"
    assert filtros.empresa_desconhecida is False
    assert BASE.check(filtros) is None


def test_index_and_accounting_codes_are_not_companies() -> None:
    filtros = resolve_filters(
        "Qual o IPCA15 usado pela WEG no 3T26?", ticker=None, quarter=None, companies=COMPANIES
    )
    assert filtros.empresa_desconhecida is False


def test_opinion_is_checked_before_unknown_company() -> None:
    filtros = resolve_filters(
        "Vale a pena comprar NATU3?", ticker=None, quarter=None, companies=COMPANIES
    )
    assert BASE.check(filtros) == "out_of_scope"


def test_lowercase_or_word_without_code_shape_is_not_a_ticker() -> None:
    filtros = resolve_filters(
        "a WEG segue no rumo certo?", ticker=None, quarter=None, companies=COMPANIES
    )
    assert filtros.empresa_desconhecida is False
