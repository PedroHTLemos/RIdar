"""Comparações (etapa 9e): lados empresa x trimestre, ausência por lado e recusa."""

from ridar.rag.query import (
    MAX_LADOS,
    CompanyRef,
    KnowledgeBase,
    Lado,
    NomeEmpresa,
    Quarter,
    resolve_filters,
)

T1_23 = Quarter(2023, 1)
T2_26 = Quarter(2026, 2)
T3_26 = Quarter(2026, 3)
CADASTRO = [
    CompanyRef("WEGE3", "WEG S.A."),
    CompanyRef("ITUB4", "Itaú Unibanco S.A."),
    CompanyRef("MGLU3", "Magazine Luiza S.A."),
]
NOMES = (
    NomeEmpresa("NATU3", ("Natura",), "nome"),
    NomeEmpresa("CMIN3", ("CSN Mineração",), "nome"),
    NomeEmpresa("MGLU3", ("Magalu",), "nome"),
)
BASE = KnowledgeBase(
    quarters={
        "WEGE3": frozenset({T2_26, T3_26}),
        "ITUB4": frozenset({T2_26}),
        "MGLU3": frozenset({T2_26, T3_26}),
    }
)


def _f(question: str):  # type: ignore[no-untyped-def]
    return resolve_filters(question, ticker=None, quarter=None, companies=CADASTRO, nomes=NOMES)


def test_pergunta_simples_nao_muda() -> None:
    filtros = _f("Qual a receita da WEG no 3T26?")
    assert filtros.ticker == "WEGE3"
    assert filtros.quarter == T3_26
    assert filtros.lados == ()
    assert BASE.check(filtros) is None


def test_uma_empresa_dois_trimestres_vira_dois_lados() -> None:
    # ct01
    filtros = _f(
        "Qual foi a receita operacional líquida da WEG no 2T26 e no 3T26, e quanto ela variou?"
    )
    assert filtros.ticker is None
    assert filtros.lados == (Lado("WEGE3", T2_26), Lado("WEGE3", T3_26))
    assert BASE.check(filtros) is None
    assert BASE.situacao(filtros.lados) == (list(filtros.lados), [])


def test_duas_empresas_um_trimestre_vira_dois_lados() -> None:
    # ce01
    filtros = _f("Qual tinha maior lucro líquido no 2T26, o Itaú ou a WEG?")
    assert filtros.lados == (Lado("ITUB4", T2_26), Lado("WEGE3", T2_26))
    assert BASE.check(filtros) is None


def test_empresa_fora_da_base_vira_lado_ausente_e_nao_recusa() -> None:
    # cp01: WEG x Natura no 2T26
    filtros = _f("Compare a receita operacional líquida da WEG com a da Natura no 2T26.")
    assert filtros.lados == (Lado("WEGE3", T2_26), Lado("NATU3", T2_26))
    assert BASE.check(filtros) is None
    presentes, ausentes = BASE.situacao(filtros.lados)
    assert presentes == [Lado("WEGE3", T2_26)]
    assert ausentes == [Lado("NATU3", T2_26)]


def test_trimestre_sem_documento_vira_lado_ausente_e_nao_recusa() -> None:
    # cp02: WEG 1T23 (sem documento) x WEG 3T26
    filtros = _f("Compare a receita operacional líquida da WEG no 1T23 com a do 3T26.")
    assert filtros.lados == (Lado("WEGE3", T1_23), Lado("WEGE3", T3_26))
    assert BASE.check(filtros) is None
    presentes, ausentes = BASE.situacao(filtros.lados)
    assert presentes == [Lado("WEGE3", T3_26)]
    assert ausentes == [Lado("WEGE3", T1_23)]


def test_recusa_so_quando_nenhum_lado_esta_na_base() -> None:
    assert BASE.check(_f("Compare a Natura com a CSN Mineração no 2T26")) == "company_not_in_base"
    assert BASE.check(_f("Compare a WEG no 1T23 e no 3T23")) == "quarter_not_in_base"


def test_opiniao_sobre_comparacao_e_out_of_scope_antes_de_tudo() -> None:
    filtros = _f("Vale a pena comparar a WEG e o Itaú no 2T26?")
    assert filtros.out_of_scope is True
    assert BASE.check(filtros) == "out_of_scope"


def test_empresas_sem_trimestre_viram_lados_sem_trimestre() -> None:
    filtros = _f("Quanto a WEG e o Itaú tiveram de lucro?")
    assert filtros.lados == (Lado("WEGE3", None), Lado("ITUB4", None))


def test_lados_sao_limitados_a_quatro_na_ordem_da_pergunta() -> None:
    filtros = _f("Compare a WEG e a Magalu nos 2T26, 3T26 e 1T26")
    assert len(filtros.lados) == MAX_LADOS == 4
    assert filtros.lados[0] == Lado("WEGE3", T2_26)
    assert filtros.lados[-1] == Lado("MGLU3", T2_26)


def test_trimestres_na_ordem_da_pergunta_sem_repeticao() -> None:
    from ridar.rag.query import find_quarters

    assert find_quarters("entre o 3T26 e o 2T26, e de novo 3T26") == [T3_26, T2_26]
