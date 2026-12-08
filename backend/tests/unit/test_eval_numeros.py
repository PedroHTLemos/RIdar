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


def test_bilhao_bate_com_milhoes_exatos_e_escala_certa() -> None:
    cmp = comparar("R$ 2.400 milhões", "R$ 2,4 bilhões")
    assert cmp.valor_certo is True and cmp.escala_certa is True


def test_escala_certa_quando_a_ordem_de_grandeza_bate() -> None:
    assert comparar("R$ 100,6 bilhões", "R$ 100.640 milhões").escala_certa is True
    cmp = comparar("R$ 1.599.007 mil", "R$ 1,6 bilhão")
    assert cmp.valor_certo is True and cmp.escala_certa is True


def test_escala_errada_so_por_fator_de_mil_ou_mais() -> None:
    erro_de_mil = comparar("R$ 10 mil", "R$ 10 milhões")
    assert erro_de_mil.valor_certo is False and erro_de_mil.escala_certa is False
    erro_pequeno = comparar("R$ 10 milhões", "R$ 10,5 milhões")
    assert erro_pequeno.escala_certa is True


def test_sinal_por_parenteses_e_por_palavra() -> None:
    cmp = comparar("negativa em R$2,4 bilhões", "R$ 2.400 milhões")
    assert cmp.valor_certo is True and cmp.sinal_certo is False
    assert comparar("R$ (1.526) milhões", "R$ (1.526) milhões").sinal_certo is True


def test_mesmo_numero_com_escala_de_mil_errada() -> None:
    cmp = comparar("R$ 1.599.007 mil", "R$ 1.599.007 milhões")
    assert cmp.valor_certo is False and cmp.escala_certa is False


def test_despesa_entre_parenteses_aceita_resposta_positiva() -> None:
    cmp = comparar(
        "R$ (16.728) milhões",
        "O total foi de R$ 16.728 milhões [1].",
        contexto="qual foi o total de despesas não decorrentes de juros?",
    )
    assert cmp.valor_certo is True and cmp.sinal_certo is True


def test_inversao_de_sentido_continua_erro() -> None:
    assert comparar("R$ 50 milhões", "prejuízo de R$ 50 milhões").sinal_certo is False
    assert (
        comparar("R$ (50) milhões", "lucro de R$ 50 milhões", contexto="resultado").sinal_certo
        is False
    )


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
    cmp = comparar("50 milhões", "50 milhões e prejuízo de 50 milhões")
    assert cmp.decidido is False and cmp.motivo == "candidatos_conflitantes"


def test_contem_valor_aceita_o_mesmo_numero_com_outra_unidade() -> None:
    from eval.numeros import contem_valor

    assert contem_valor("| 3T26: 8.898,7 |", "R$ 8.898,7 milhões") is True
    assert contem_valor("Receita: R$ 8.898,7 milhões", "8.898,7") is True


def test_contem_valor_recusa_outro_numero() -> None:
    from eval.numeros import contem_valor

    assert contem_valor("| 3T26: 8.943,6 |", "R$ 8.898,7 milhões") is False
    assert contem_valor("texto sem número", "R$ 8.898,7 milhões") is False


def test_contem_valor_aceita_tabela_em_mil_com_resposta_em_milhoes() -> None:
    from eval.numeros import contem_valor

    # Tabela do release em R$ mil ("10.143.555") e resposta em milhões ("10.143,6").
    assert contem_valor("Receita líquida 2T26: 10.143.555", "R$ 10.143,6 milhões") is True
    assert contem_valor("Receita líquida 2T26: 10.143.555", "R$ 10,1 milhões") is False
    assert contem_valor("Receita líquida 2T26: 10.143.555", "R$ 10.143,6 bilhões") is False


def test_numeros_nao_citados_aceita_valor_em_outra_escala() -> None:
    from eval.numeros import numeros_nao_citados

    assert numeros_nao_citados("receita R$ 10.143,6 milhões", "2T26: 10.143.555") == []
    assert numeros_nao_citados("receita R$ 9.999,0 milhões", "2T26: 10.143.555") == ["9.999,0"]


def test_variacao_negativa_com_sinal_ou_entre_parenteses_e_o_mesmo_valor() -> None:
    # O medidor lê "-0,1%" e "(0,1)%" como o mesmo número com o mesmo sinal.
    cmp = comparar("-0,1%", "(0,1)%")
    assert cmp.valor_certo is True
    assert cmp.sinal_certo is True
    assert comparar("-0,1%", "-0,1%").sinal_certo is True


def test_contem_valor_bilhoes_bate_com_tabela_em_milhoes_declarada_nd17() -> None:
    from eval.numeros import contem_valor

    # nd17: a referência é "R$ 38,6 bilhões"; a tabela do release traz 38.613 em R$ milhões.
    tabela = "Fluxo de caixa livre | 2T26: 38.613 | Unidade: R$ milhões (declarada na tabela)"
    assert contem_valor(tabela, "R$ 38,6 bilhões") is True
    assert contem_valor(tabela, "R$ 38,9 bilhões") is False


def test_contem_valor_milhoes_bate_com_tabela_em_bilhoes_declarada() -> None:
    from eval.numeros import contem_valor

    tabela = "Fluxo de caixa livre | 2T26: 38,6 | Unidade: R$ bilhões"
    assert contem_valor(tabela, "R$ 38.613 milhões") is True
    assert contem_valor(tabela, "R$ 38.900 milhões") is False


def test_escala_declarada_nao_confunde_milhoes_com_mil() -> None:
    from eval.numeros import _escala_declarada

    assert _escala_declarada("Unidade: R$ milhões") == 10**6
    assert _escala_declarada("Unidade: R$ mil") == 10**3
    assert _escala_declarada("Unidade: R$ bilhões") == 10**9
    assert _escala_declarada("texto sem unidade") is None


def test_sem_unidade_declarada_bilhoes_nao_vira_mil() -> None:
    from eval.numeros import contem_valor

    # Sem unidade no trecho, o número sem escala só bate na escala da referência (ou mil, se ela
    # for em milhões): 10.143.555 não é 10,1 bilhões.
    assert contem_valor("Receita 2T26: 10.143.555", "R$ 10,1 bilhões") is False


def test_sinal_negativo_com_moeda_colada_ou_entre_parenteses_nt08() -> None:
    from eval.numeros import comparar, extrair

    # nt08: "-R$ 1.526 milhões" é negativo; "(R$ 1.526) milhões" também.
    assert extrair("-R$ 1.526 milhões")[0].negativo is True
    assert extrair("(R$ 1.526) milhões")[0].negativo is True
    assert extrair("R$ (1.526) milhões")[0].negativo is True
    assert extrair("R$ -1.526 milhões")[0].negativo is True
    # Traço de lista não é sinal: "- R$ 1.526 milhões" é positivo.
    assert extrair("- R$ 1.526 milhões")[0].negativo is False
    # Referência do nt08 (resposta_esperada_pdf): "R$ (1.526) milhões".
    ref = "R$ (1.526) milhões"
    cmp = comparar(ref, "-R$ 1.526 milhões", contexto="resultado financeiro líquido")
    assert cmp.valor_certo is True and cmp.sinal_certo is True
    cmp = comparar(ref, "R$ 1.526 milhões", contexto="resultado financeiro líquido")
    assert cmp.sinal_certo is False
