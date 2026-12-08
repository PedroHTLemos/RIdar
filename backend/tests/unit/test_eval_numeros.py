import pytest

from eval.numeros import comparar, extrair


@pytest.mark.parametrize(
    ("texto", "numero", "escala", "negativo", "percentual"),
    [
        ("1.599.007", 1_599_007, 1, False, False),
        ("8.943,6", 8943.6, 1, False, False),
        ("(16.728)", 16728, 1, True, False),
        ("negativo em R$50,4 milhões", 50.4, 10**6, True, False),
        ("negativa em R$2,4 bilhões", 2.4, 10**9, True, False),
        ("US$ 0,10 bilhão", 0.10, 10**9, False, False),
        ("78 milhões de reais", 78, 10**6, False, False),
        ("R$ 1.599.007 mil", 1_599_007, 10**3, False, False),
        ("10,9%", 10.9, 1, False, True),
    ],
)
def test_formatos_do_relatorio(
    texto: str, numero: float, escala: int, negativo: bool, percentual: bool
) -> None:
    (v,) = extrair(texto)
    assert (v.numero, v.escala, v.negativo, v.percentual) == (numero, escala, negativo, percentual)


def test_periodo_do_trimestre_nao_vira_numero() -> None:
    assert extrair("no 3T26 a receita foi R$ 10 mil") == extrair("a receita foi R$ 10 mil")


def test_arredondamento_coerente_aceito_e_incoerente_recusado() -> None:
    assert comparar("8.943,6 milhões", "8,9 bilhões").valor_certo is True
    assert comparar("8.943,6 milhões", "9,0 bilhões").valor_certo is False


def test_bilhao_bate_com_milhoes_exatos() -> None:
    assert comparar("R$ 2.400 milhões", "R$ 2,4 bilhões").valor_certo is True
    assert comparar("R$ 2.400 milhões", "R$ 2,4 bilhões").escala_certa is False


def test_sinal_por_parenteses_e_por_palavra() -> None:
    cmp = comparar("negativa em R$2,4 bilhões", "R$ 2.400 milhões")
    assert cmp.valor_certo is True and cmp.sinal_certo is False
    assert comparar("R$ (1.526) milhões", "R$ (1.526) milhões").sinal_certo is True


def test_escala_errada_mesmo_valor() -> None:
    cmp = comparar("R$ 1.599.007 mil", "R$ 1.599.007 milhões")
    assert cmp.valor_certo is False


def test_percentual_bate_com_texto() -> None:
    cmp = comparar("10,9%", "desvalorização de 10,9%")
    assert cmp.decidido and cmp.valor_certo and cmp.escala_certa and cmp.sinal_certo


def test_resposta_sem_numero_vai_para_o_juiz() -> None:
    cmp = comparar("10,9%", "não encontrei esse dado")
    assert cmp.decidido is False and cmp.motivo == "sem_numero"


def test_varios_candidatos_sem_acerto_vai_para_o_juiz() -> None:
    cmp = comparar("10,9%", "cresceu 3% no ano e 4% no trimestre")
    assert cmp.decidido is False and cmp.motivo == "varios_candidatos_sem_acerto"


def test_candidatos_que_batem_e_discordam_vao_para_o_juiz() -> None:
    cmp = comparar("50 milhões", "50 milhões e -50 milhões")
    assert cmp.decidido is False and cmp.motivo == "candidatos_conflitantes"
