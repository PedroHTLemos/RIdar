import pytest

from ridar.rag.query import (
    CompanyRef,
    KnowledgeBase,
    NomeEmpresa,
    Quarter,
    QueryFilters,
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


NOMES = (
    NomeEmpresa("VALE3", ("Vale",), "nome_no_meio"),
    NomeEmpresa("NATU3", ("Natura",), "nome"),
    NomeEmpresa("ABEV3", ("Ambev",), "nome"),
    NomeEmpresa("RAIL3", ("Rumo",), "nome_no_meio"),
    NomeEmpresa("VIVT3", ("Vivo",), "nome_no_meio"),
    NomeEmpresa("WEGE3", ("WEG",), "nome"),
    NomeEmpresa("PETR3", ("Petrobras",), "nome"),
    NomeEmpresa("PETR4", ("Petrobras",), "nome"),
    NomeEmpresa("BBDC3", ("Bradesco",), "nome"),
    NomeEmpresa("BBDC4", ("Bradesco",), "nome"),
    NomeEmpresa("CMIN3", ("CSN Mineração",), "nome"),
    NomeEmpresa("CSNA3", ("CSN",), "nome"),
)


def _filtros(question: str) -> QueryFilters:
    return resolve_filters(question, ticker=None, quarter=None, companies=COMPANIES, nomes=NOMES)


def test_company_outside_the_base_is_refused_by_name() -> None:
    filtros = _filtros("Qual o lucro líquido da Ambev no 3T26?")
    assert filtros.empresas_citadas == ("ABEV3",)
    assert BASE.check(filtros) == "company_not_in_base"


def test_vale_as_common_verb_at_sentence_start_is_not_a_company() -> None:
    filtros = _filtros("Vale a pena investir na Petrobras?")
    assert BASE.check(filtros) == "out_of_scope"  # opinião é checada antes de empresa
    assert _filtros("Vale a pena ver o resultado?").empresas_citadas == ()


def test_vale_as_company_mid_sentence_is_refused() -> None:
    filtros = _filtros("Qual a receita da Vale no 3T26?")
    assert filtros.empresas_citadas == ("VALE3",)
    assert BASE.check(filtros) == "company_not_in_base"


def test_rumo_in_lowercase_is_not_a_company() -> None:
    assert _filtros("a WEG segue no rumo certo?").empresas_citadas == ()
    assert BASE.check(_filtros("a WEG segue no rumo certo?")) is None


def test_rumo_capitalized_mid_sentence_is_refused() -> None:
    assert BASE.check(_filtros("Qual a receita da Rumo no 3T26?")) == "company_not_in_base"


def test_lowercase_natura_is_not_matched_but_capitalized_is() -> None:
    assert _filtros("qual o lucro da natura?").empresas_citadas == ()
    assert BASE.check(_filtros("qual o lucro da Natura?")) == "company_not_in_base"


def test_company_in_base_is_not_refused_even_with_company_outside_it() -> None:
    # Etapa 9e: WEG x Natura é comparação. A WEG fica como lado presente; a Natura, ausente.
    filtros = _filtros("Compare a WEG com a Natura no 3T26")
    assert filtros.ticker is None
    assert [lado.ticker for lado in filtros.lados] == ["WEGE3", "NATU3"]
    assert BASE.check(filtros) is None


def test_name_and_code_of_company_outside_base_are_both_refused() -> None:
    assert BASE.check(_filtros("Qual a receita da NATU3?")) == "company_not_in_base"


def test_code_outside_the_list_is_refused_and_index_codes_are_not_companies() -> None:
    assert BASE.check(_filtros("Qual o lucro da XPTO4?")) == "company_not_in_base"
    assert _filtros("Qual o IPCA15 no 3T26?").empresas_citadas == ()


def test_b3_as_exchange_is_not_a_company_name() -> None:
    assert _filtros("Quanto a B3 negociou no 3T26?").empresas_citadas == ()


def test_bradesco_keeps_both_share_classes() -> None:
    assert _filtros("Qual o lucro do Bradesco?").empresas_citadas == ("BBDC3", "BBDC4")


def test_longest_name_wins_over_its_prefix() -> None:
    assert _filtros("Qual a receita da CSN Mineração?").empresas_citadas == ("CMIN3",)


def test_vivo_is_a_company_only_mid_sentence() -> None:
    assert BASE.check(_filtros("Compare a Natura e a Vivo no 3T26")) == "company_not_in_base"
    assert _filtros("Vivo ganhou clientes no 3T26?").empresas_citadas == ()


# Empresa citada pela pergunta filtra a busca quando é uma só da base (etapa 9a2).
CADASTRO = [
    CompanyRef("WEGE3", "WEG S.A."),
    CompanyRef("MGLU3", "Magazine Luiza S.A."),
    CompanyRef("PETR4", "Petróleo Brasileiro S.A. - Petrobras"),
]
NOMES_BASE = (
    NomeEmpresa("MGLU3", ("Magalu",), "nome"),
    NomeEmpresa("PETR3", ("Petrobras",), "nome"),
    NomeEmpresa("PETR4", ("Petrobras",), "nome"),
    NomeEmpresa("NATU3", ("Natura",), "nome"),
)
BASE_TRES = KnowledgeBase(
    quarters={
        "WEGE3": frozenset({WEG_3T26}),
        "MGLU3": frozenset({WEG_3T26}),
        "PETR4": frozenset({WEG_3T26}),
    }
)


def _filtros_base(question: str, ticker: str | None = None) -> QueryFilters:
    return resolve_filters(
        question, ticker=ticker, quarter=None, companies=CADASTRO, nomes=NOMES_BASE
    )


def test_empresa_citada_pelo_nome_filtra_pelo_ticker() -> None:
    filtros = _filtros_base("Qual foi a receita líquida da Magalu no 3T26?")
    assert filtros.ticker == "MGLU3"
    assert filtros.empresas_citadas == ()
    assert BASE_TRES.check(filtros) is None


def test_ticker_na_pergunta_filtra() -> None:
    filtros = _filtros_base("Qual o lucro da WEGE3 no 3T26?")
    assert filtros.ticker == "WEGE3"


def test_duas_empresas_da_base_nao_filtram_por_ticker() -> None:
    # Comparações ficam para a etapa 9e: sem filtro de ticker, e nada é recusado.
    filtros = _filtros_base("Compare a WEG com a Magalu no 3T26")
    assert filtros.ticker is None
    assert BASE_TRES.check(filtros) is None


def test_ticker_explicito_prevalece_sobre_a_empresa_citada() -> None:
    # Request com ticker=WEGE3 e pergunta sobre a Magalu: o filtro segue a WEG, como antes.
    filtros = _filtros_base("Qual foi a receita líquida da Magalu no 3T26?", ticker="wege3")
    assert filtros.ticker == "WEGE3"
    assert filtros.empresas_citadas == ()


def test_nome_com_dois_tickers_da_mesma_empresa_filtra_o_da_base() -> None:
    # Petrobras casa com PETR3 e PETR4; só PETR4 está na base.
    filtros = _filtros_base("Qual o EBITDA ajustado da Petrobras no 2T26?")
    assert filtros.ticker == "PETR4"


def test_empresa_fora_da_base_continua_recusada_sem_filtro() -> None:
    filtros = _filtros_base("Qual a receita da Natura no 3T26?")
    assert filtros.ticker is None
    assert BASE_TRES.check(filtros) == "company_not_in_base"


def test_opiniao_sobre_empresa_citada_continua_out_of_scope() -> None:
    filtros = _filtros_base("Vale a pena investir na Petrobras?")
    assert filtros.out_of_scope is True
    assert BASE_TRES.check(filtros) == "out_of_scope"
