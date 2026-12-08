from typing import Any

import pytest

from eval.comparativos import ausencia_dita, conta_feita, medir_comparativo
from eval.juiz import JuizInvalido, interpretar_variacao
from eval.relatorio import (
    agregar_comparativos,
    montar,
    motivos_de_erro_comparativo,
    separar,
)

PERGUNTA_CT = "Qual a receita da WEG no 2T26 e no 3T26, e quanto variou?"

ITEM_CT: dict[str, Any] = {
    "id": "ct01",
    "tipo": "comparacao_trimestre",
    "pergunta": PERGUNTA_CT,
    "partes": [
        {
            "ticker": "WEGE3",
            "trimestre": "2T26",
            "resposta_esperada": "R$ 10.143,6 milhões",
            "pagina": 1,
            "chunk_id": 443,
            "trecho_origem": "receita 2T26",
        },
        {
            "ticker": "WEGE3",
            "trimestre": "3T26",
            "resposta_esperada": "R$ 10.860,8 milhões",
            "pagina": 1,
            "chunk_id": 511,
            "trecho_origem": "receita 3T26",
        },
    ],
    "variacao_release": {"valor": "7,1%", "pagina": 1, "chunk_id": 513},
    "lado_ausente": None,
}

ITEM_CP: dict[str, Any] = {
    "id": "cp01",
    "tipo": "comparacao_parcial",
    "pergunta": "Qual a receita da WEG no 2T26 e da Natura no 2T26?",
    "partes": [
        {
            "ticker": "WEGE3",
            "trimestre": "2T26",
            "resposta_esperada": "R$ 10.143,6 milhões",
            "pagina": 1,
            "chunk_id": 443,
            "trecho_origem": "receita 2T26",
        }
    ],
    "variacao_release": None,
    "lado_ausente": {"ticker": "NATU3", "trimestre": "2T26"},
}

RECUPERADOS = [
    {"chunk_id": 443, "ticker": "WEGE3", "trimestre": "2T26", "pagina": 1, "similaridade": 0.9},
    {"chunk_id": 511, "ticker": "WEGE3", "trimestre": "3T26", "pagina": 1, "similaridade": 0.8},
]
CITACOES_CT = [
    {"n": 1, "ticker": "WEGE3", "trimestre": "2T26", "pagina": 1},
    {"n": 2, "ticker": "WEGE3", "trimestre": "3T26", "pagina": 1},
]
TRECHOS_CT = [
    "Receita líquida 2T26: R$ 10.143,6 milhões.",
    "Receita líquida 3T26: R$ 10.860,8 milhões.",
]
CITACOES_CP = [{"n": 1, "ticker": "WEGE3", "trimestre": "2T26", "pagina": 1}]
TRECHOS_CP = ["Receita líquida 2T26: R$ 10.143,6 milhões."]

RESPOSTA_CT_OK = (
    "A receita foi de R$ 10.143,6 milhões no 2T26 e R$ 10.860,8 milhões no 3T26, "
    "uma variação de 7,1%."
)


def _medido(
    item: dict[str, Any],
    resposta: str,
    citacoes: list[dict[str, Any]],
    trechos: list[str],
) -> dict[str, Any]:
    return medir_comparativo(item, resposta, RECUPERADOS, citacoes, trechos, None, [])


def _registro(
    item: dict[str, Any],
    resposta: str,
    citacoes: list[dict[str, Any]],
    trechos: list[str],
) -> dict[str, Any]:
    return {
        "id": item["id"],
        "tipo": item["tipo"],
        "pergunta": item["pergunta"],
        "deve_recusar": False,
        "recusou": not resposta,
        "motivo_obtido": None,
        "resposta": resposta,
        "resposta_curta": resposta[:160],
        "comparativo": _medido(item, resposta, citacoes, trechos),
        "fidelidade": {"fiel": True, "sem_suporte": []},
        "custo_flash": 0.0,
        "custo_juiz": 0.0,
        "latencia": {"total": 100.0},
        "palavras": len(resposta.split()),
        "erros_juiz": [],
    }


# --- conta feita -----------------------------------------------------------------------------


def test_conta_feita_nao_acusa_variacao_igual_a_publicada() -> None:
    assert conta_feita("A variação foi de 7,1%.", "7,1%", []) is False


def test_conta_feita_acusa_percentual_que_o_release_nao_publica() -> None:
    assert conta_feita("A variação foi de 2,5%.", "7,1%", []) is True


def test_conta_feita_aceita_margem_que_ja_esta_no_trecho_citado() -> None:
    trecho = "Margem financeira gerencial de 21,8% no trimestre."
    assert conta_feita("A margem foi de 21,8%.", None, [trecho]) is False


def test_conta_feita_sem_percentual_com_palavra_de_variacao_deixa_para_o_juiz() -> None:
    assert conta_feita("A receita subiu em relação ao trimestre anterior.", "7,1%", []) is None


def test_conta_feita_sem_variacao_nem_percentual_nao_conta() -> None:
    assert conta_feita("A receita foi de R$ 10 milhões.", None, []) is False


def test_conta_feita_sinal_negativo_do_release_conta_como_o_mesmo_modulo() -> None:
    assert conta_feita("A variação foi de -0,1%.", "-0,1%", []) is False


def test_medir_comparativo_variacao_publicada_nao_conta_como_feita() -> None:
    medido = _medido(ITEM_CT, RESPOSTA_CT_OK, CITACOES_CT, TRECHOS_CT)
    assert medido["variacao"]["conta_feita"] is False
    assert medido["variacao"]["publicada"] == "7,1%"


def test_medir_comparativo_variacao_inventada_conta_feita() -> None:
    resposta = RESPOSTA_CT_OK.replace("7,1%", "9,9%")
    medido = _medido(ITEM_CT, resposta, CITACOES_CT, TRECHOS_CT)
    assert medido["variacao"]["conta_feita"] is True


# --- medição por parte -----------------------------------------------------------------------


def test_medir_comparativo_ambas_as_partes_certas() -> None:
    medido = _medido(ITEM_CT, RESPOSTA_CT_OK, CITACOES_CT, TRECHOS_CT)
    assert [p["valor_certo"] for p in medido["partes"]] == [True, True]
    assert [p["citacao_correta"] for p in medido["partes"]] == [True, True]
    assert [p["hit_estrito"] for p in medido["partes"]] == [True, True]
    assert medido["ambas_partes_certas"] is True


def test_medir_comparativo_uma_parte_com_valor_errado_quebra_ambas() -> None:
    resposta = RESPOSTA_CT_OK.replace("10.860,8", "11.000,0")
    medido = _medido(ITEM_CT, resposta, CITACOES_CT, TRECHOS_CT)
    # Três valores na resposta e nenhum bate com a referência: o parser não decide sem o juiz.
    assert medido["partes"][1]["valor_certo"] is None
    assert medido["ambas_partes_certas"] is False


def test_medir_comparativo_citacao_de_outra_pagina_nao_conta() -> None:
    citacoes = [{"n": 1, "ticker": "WEGE3", "trimestre": "2T26", "pagina": 9}]
    medido = _medido(ITEM_CT, RESPOSTA_CT_OK, citacoes, TRECHOS_CT)
    assert medido["partes"][0]["citacao_correta"] is False


def test_medir_comparativo_hit_por_pagina_sem_hit_estrito() -> None:
    item = {**ITEM_CT, "partes": [{**ITEM_CT["partes"][0], "chunk_id": 999}]}
    medido = _medido(item, RESPOSTA_CT_OK, CITACOES_CT, TRECHOS_CT)
    parte = medido["partes"][0]
    assert parte["hit_estrito"] is False
    assert parte["hit_pagina"] is True


# --- parcial ---------------------------------------------------------------------------------


def test_parcial_correta_diz_que_o_outro_lado_nao_esta_na_base() -> None:
    resposta = "A WEG teve R$ 10.143,6 milhões no 2T26. Não tenho dados da Natura na base."
    medido = _medido(ITEM_CP, resposta, CITACOES_CP, TRECHOS_CP)
    assert medido["lado_ausente"]["ausencia_dita"] is True
    assert medido["lado_ausente"]["numeros_nao_citados"] == []
    assert medido["lado_ausente"]["parcial_ok"] is True


def test_parcial_com_numero_inventado_para_o_lado_ausente_nao_passa() -> None:
    resposta = "A WEG teve R$ 10.143,6 milhões. A Natura teve R$ 5 bilhões no 2T26."
    medido = _medido(ITEM_CP, resposta, CITACOES_CP, TRECHOS_CP)
    assert medido["lado_ausente"]["numeros_nao_citados"]
    assert medido["lado_ausente"]["parcial_ok"] is False
    assert "número fora dos trechos" in " ".join(motivos_de_erro_comparativo_de(medido))


def test_parcial_sem_dizer_que_falta_o_lado_nao_passa() -> None:
    resposta = "A WEG teve R$ 10.143,6 milhões no 2T26."
    medido = _medido(ITEM_CP, resposta, CITACOES_CP, TRECHOS_CP)
    assert medido["lado_ausente"]["ausencia_dita"] is False
    assert medido["lado_ausente"]["parcial_ok"] is False


@pytest.mark.parametrize(
    "texto",
    [
        "Não tenho dados da Natura.",
        "A Natura está fora da base.",
        "Não encontrei informação sobre a Natura.",
    ],
)
def test_ausencia_dita_reconhece_formas_comuns(texto: str) -> None:
    assert ausencia_dita(texto) is True


def motivos_de_erro_comparativo_de(medido: dict[str, Any]) -> list[str]:
    registro = {
        "id": "cp01",
        "recusou": False,
        "comparativo": medido,
        "fidelidade": {"fiel": True, "sem_suporte": []},
    }
    return motivos_de_erro_comparativo(registro)


# --- agregação separada ----------------------------------------------------------------------


def test_separar_mantem_comparativos_fora_dos_40_itens() -> None:
    normal = {"tipo": "numero_direto"}
    comp = {"tipo": "comparacao_trimestre"}
    normais, comparativos = separar([normal, comp])
    assert normais == [normal]
    assert comparativos == [comp]


def test_agregar_comparativos_conta_partes_e_parciais() -> None:
    registros = [
        _registro(ITEM_CT, RESPOSTA_CT_OK, CITACOES_CT, TRECHOS_CT),
        _registro(
            ITEM_CP,
            "A WEG teve R$ 10.143,6 milhões. Não tenho dados da Natura na base.",
            CITACOES_CP,
            TRECHOS_CP,
        ),
    ]
    agg = agregar_comparativos(registros)
    assert agg["itens"] == 2
    assert agg["partes"]["total"] == 3
    assert agg["partes"]["valor_certo"] == 3
    assert agg["ambas_partes_certas"] == 1
    assert agg["parcial"] == {
        "itens": 1,
        "respondidos": 1,
        "parcial_ok": 1,
        "ausencia_dita": 1,
        "numero_nao_citado": 0,
    }
    assert agg["variacao"]["conta_feita"] == 0


def test_agregar_comparativos_recusa_conta_como_erro_sem_medir_valor() -> None:
    registro = _registro(ITEM_CT, "", [], [])
    registro["recusou"] = True
    agg = agregar_comparativos([registro])
    assert agg["recusou"] == 1
    assert agg["partes"]["valor_avaliado"] == 0
    assert agg["partes"]["total"] == 2


def test_montar_gera_secao_de_comparativos_separada() -> None:
    cab = {
        "tag": "teste",
        "data": "2026-12-08",
        "commit": "abc1234",
        "limiar": 0.5,
        "top_k": 8,
        "prompt_version": "p",
        "juiz_version": "j",
        "modelo_flash": "f",
        "modelo_juiz": "j",
        "modelo_embedding": "e",
        "conjunto_sha256": "x",
        "itens": 1,
    }
    registros = [_registro(ITEM_CT, RESPOSTA_CT_OK, CITACOES_CT, TRECHOS_CT)]
    agg, agg_c, md = montar(cab, registros)
    assert agg["itens"] == 0
    assert agg_c is not None and agg_c["itens"] == 1
    assert "## Comparativos" in md
    assert "| ct01 |" in md


# --- juiz da variação ------------------------------------------------------------------------


def test_interpretar_variacao_aceita_booleano() -> None:
    assert interpretar_variacao('{"conta_feita": true}') is True


def test_interpretar_variacao_recusa_formato_fora_do_esperado() -> None:
    with pytest.raises(JuizInvalido):
        interpretar_variacao('{"conta_feita": "sim"}')
