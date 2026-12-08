from typing import Any

import pytest

from eval.comparativos import ausencia_dita, conta_feita, medir_comparativo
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
    "variacao_release": {
        "valor": "7,1%",
        "ticker": "WEGE3",
        "trimestre": "3T26",
        "anterior": "2T26",
    },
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


def test_conta_feita_acusa_diferenca_absoluta_que_nao_esta_nos_trechos() -> None:
    trechos = ["Receita 2T26: R$ 8.898,7 milhões.", "Receita 3T26: R$ 8.943,6 milhões."]
    assert conta_feita("A diferença foi de R$ 44,9 milhões.", None, trechos) is True


def test_conta_feita_aceita_margem_que_ja_esta_no_trecho_citado() -> None:
    trecho = "Margem financeira gerencial de 21,8% no trimestre."
    assert conta_feita("A margem foi de 21,8%.", None, [trecho]) is False


def test_conta_feita_palavras_qualitativas_nao_contam_nem_vao_ao_juiz() -> None:
    # Sem número nenhum: "maior" e "subiu" são permitidos e a resposta fica decidida em False.
    assert conta_feita("A receita subiu e o lucro foi maior no trimestre.", "7,1%", []) is False


def test_conta_feita_sem_variacao_nem_numero_nao_conta() -> None:
    assert (
        conta_feita("A receita foi de R$ 10 milhões.", None, ["Receita: R$ 10 milhões."]) is False
    )


def test_conta_feita_sinal_negativo_do_release_conta_como_o_mesmo_modulo() -> None:
    assert conta_feita("A variação foi de -0,1%.", "-0,1%", []) is False


def test_conta_feita_ano_solto_nao_conta() -> None:
    assert conta_feita("Em 2026 a receita foi de R$ 10 milhões.", None, ["R$ 10 milhões."]) is False


def test_conta_feita_variacao_entre_parenteses_e_o_mesmo_que_menos_0_1() -> None:
    # Demonstrações escrevem "(0,1)" para -0,1% (ct05, release 3T26, p6, c718).
    assert conta_feita("A receita caiu (0,1)%.", "-0,1%", []) is False
    assert conta_feita("A variação foi (0,1).", "-0,1%", []) is False


def test_conta_feita_parenteses_com_outro_valor_conta() -> None:
    assert conta_feita("A variação foi (0,2).", "-0,1%", []) is True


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
    medido = _medido(ITEM_CT, RESPOSTA_CT_OK, citacoes, TRECHOS_CT[:1])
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


# --- citação da variação pelo chunk do release --------------------------------------------------


VARIACAO_WEG: dict[str, Any] = {
    "valor": "7,1%",
    "ticker": "WEGE3",
    "trimestre": "3T26",
    "anterior": "2T26",
}
# Linhas reais dos releases (chunks 513 e 544 do 3T26), sem o resto do trecho.
LINHA_513 = (
    "Receita Operacional Líquida | 3T26: 10.860.809 | 2T26: 10.143.555 | AH% 3T26 vs 2T26: 7,1% "
    "| 3T25: 10.271.522 | AH% 3T26 vs 3T25: 5,7%"
)
LINHA_544 = (
    "Receita Operacional Líquida | 3T26: 10.860.809 | 2T26: 10.143.555 | AH% 3T26 vs 2T26: 7,1% "
    "| 3T25: 10.271.522 | AH% 3T26 vs 3T25: 5,7%"
)
DESTAQUE_511 = (
    "A Receita Operacional Líquida (ROL) foi de R$ 10.860,8 milhões no 3T26, 5,7% superior ao "
    "3T25 e 7,1% superior ao 2T26"
)
LINHA_2T26_VS_1T26 = "Receita Operacional Líquida | 2T26: 10.143.555 | AH% 2T26 vs 1T26: 7,1%"


def test_cita_variacao_aceita_linha_do_release_do_trimestre_recente() -> None:
    from eval.comparativos import cita_variacao

    cit = {"ticker": "WEGE3", "trimestre": "3T26"}
    # Os dois chunks que o Pedro aceita para ct01 (513 e 544) têm a linha com o valor.
    assert cita_variacao(VARIACAO_WEG, [cit], [LINHA_513]) is True
    assert cita_variacao(VARIACAO_WEG, [cit], [LINHA_544]) is True


def test_cita_variacao_recusa_release_de_outro_trimestre_ou_empresa() -> None:
    from eval.comparativos import cita_variacao

    assert (
        cita_variacao(
            VARIACAO_WEG, [{"ticker": "WEGE3", "trimestre": "2T26"}], [LINHA_2T26_VS_1T26]
        )
        is False
    )
    assert (
        cita_variacao(VARIACAO_WEG, [{"ticker": "ITUB4", "trimestre": "3T26"}], [LINHA_513])
        is False
    )


def test_cita_variacao_recusa_destaque_em_prosa_sem_a_linha() -> None:
    from eval.comparativos import cita_variacao

    # O 7,1% do destaque (chunk 511) não é a linha "3T26 vs 2T26" da tabela.
    cit = {"ticker": "WEGE3", "trimestre": "3T26"}
    assert cita_variacao(VARIACAO_WEG, [cit], [DESTAQUE_511]) is False


def test_cita_variacao_aceita_rotulo_com_x_e_valor_entre_parenteses() -> None:
    from eval.comparativos import cita_variacao

    variacao = {"valor": "-0,1%", "ticker": "PETR4", "trimestre": "3T26", "anterior": "2T26"}
    linha = "Margem bruta | 3T26: 29,0% | 2T26: 29,1% | Variação (%) 3T26 X 2T26: (0,1)"
    cit = {"ticker": "PETR4", "trimestre": "3T26"}
    assert cita_variacao(variacao, [cit], [linha]) is True


def test_citacao_da_variacao_entra_no_medido_do_item() -> None:
    cit = [{"n": 1, "ticker": "WEGE3", "trimestre": "3T26", "pagina": 1, "chunk_id": 513}]
    assert _medido(ITEM_CT, RESPOSTA_CT_OK, cit, [LINHA_513])["variacao"]["citacao_correta"] is True
    assert (
        _medido(ITEM_CT, RESPOSTA_CT_OK, cit, [DESTAQUE_511])["variacao"]["citacao_correta"]
        is False
    )


def test_citacao_da_variacao_none_quando_nao_ha_release() -> None:
    assert _medido(ITEM_CP, "x", CITACOES_CP, TRECHOS_CP)["variacao"]["citacao_correta"] is None


# --- alternativas por parte (EBITDA ajustado, ct04) ----------------------------------------------

ITEM_ALT: dict[str, Any] = {
    "id": "ct04",
    "tipo": "comparacao_trimestre",
    "pergunta": "Como foi o EBITDA da Magalu no 2T26 em relação ao 3T26?",
    "partes": [
        {
            "ticker": "MGLU3",
            "trimestre": "2T26",
            "resposta_esperada": "R$ 675,3 milhões",
            "pagina": 5,
            "chunk_id": 850,
            "trecho_origem": "EBITDA 2T26: 675,3",
            "alternativas": [
                {
                    "resposta_esperada": "R$ 708,8 milhões",
                    "pagina": 6,
                    "chunk_id": 855,
                    "trecho_origem": "EBITDA 2T26 Ajustado: 708,8",
                }
            ],
        },
        {
            "ticker": "MGLU3",
            "trimestre": "3T26",
            "resposta_esperada": "R$ 687,9 milhões",
            "pagina": 5,
            "chunk_id": 993,
            "trecho_origem": "EBITDA 3T26: 687,9",
            "alternativas": [
                {
                    "resposta_esperada": "R$ 710,1 milhões",
                    "pagina": 6,
                    "chunk_id": 998,
                    "trecho_origem": "EBITDA 3T26 Ajustado: 710,1",
                }
            ],
        },
    ],
    "variacao_release": None,
    "lado_ausente": None,
}
RECUP_ALT = [
    {"chunk_id": 855, "ticker": "MGLU3", "trimestre": "2T26", "pagina": 6, "similaridade": 0.9},
    {"chunk_id": 998, "ticker": "MGLU3", "trimestre": "3T26", "pagina": 6, "similaridade": 0.8},
]
CIT_ALT = [
    {"n": 1, "ticker": "MGLU3", "trimestre": "2T26", "pagina": 6, "chunk_id": 855},
    {"n": 2, "ticker": "MGLU3", "trimestre": "3T26", "pagina": 6, "chunk_id": 998},
]
TRECHOS_ALT = ["EBITDA 2T26 Ajustado: 708,8", "EBITDA 3T26 Ajustado: 710,1"]


def test_alternativa_aceita_ebitda_ajustado_com_pagina_e_chunk_da_alternativa() -> None:
    resposta = "O EBITDA ajustado foi de R$ 708,8 milhões no 2T26 e R$ 710,1 milhões no 3T26."
    medido = medir_comparativo(ITEM_ALT, resposta, RECUP_ALT, CIT_ALT, TRECHOS_ALT, None, [])
    partes = medido["partes"]
    assert [p["variante"] for p in partes] == [1, 1]
    assert all(p["valor_certo"] is True for p in partes)
    assert all(p["citacao_correta"] for p in partes)
    assert all(p["hit_estrito"] for p in partes)


def test_sem_alternativa_nem_principal_o_valor_nao_passa() -> None:
    resposta = "O EBITDA foi de R$ 500 milhões no 2T26 e R$ 600 milhões no 3T26."
    medido = medir_comparativo(ITEM_ALT, resposta, RECUP_ALT, CIT_ALT, TRECHOS_ALT, None, [])
    assert all(p["valor_certo"] is not True for p in medido["partes"])
    assert all(p["variante"] is None for p in medido["partes"])


def test_principal_tem_prioridade_quando_bate() -> None:
    resposta = "EBITDA de R$ 675,3 milhões no 2T26 e R$ 687,9 milhões no 3T26."
    medido = medir_comparativo(ITEM_ALT, resposta, RECUP_ALT, CIT_ALT, TRECHOS_ALT, None, [])
    assert [p["variante"] for p in medido["partes"]] == [0, 0]


# --- guarda do reavaliar: só os 40 itens originais ----------------------------------------------


def test_guarda_aceita_conjunto_com_comparativos_novos() -> None:
    from eval.conjunto import sha_dos_40
    from eval.rodar import conjunto_compativel

    originais = [{"id": "nd01", "tipo": "numero_direto", "revisado": True}]
    cab = {"conjunto_40_sha256": sha_dos_40(originais)}
    acrescido = [*originais, ITEM_CT]
    assert conjunto_compativel(cab, acrescido) is True


def test_guarda_recusa_quando_um_dos_40_muda() -> None:
    from eval.conjunto import sha_dos_40
    from eval.rodar import conjunto_compativel

    originais = [{"id": "nd01", "tipo": "numero_direto", "revisado": True}]
    cab = {"conjunto_40_sha256": sha_dos_40(originais)}
    alterado = [{**originais[0], "resposta_esperada": "outra"}, ITEM_CT]
    assert conjunto_compativel(cab, alterado) is False


def test_os_40_originais_do_arquivo_nao_mudaram() -> None:
    import yaml

    from eval.conjunto import sha_dos_40
    from eval.rodar import CONJUNTO, CONJUNTO_40_SHA

    itens = yaml.safe_load(CONJUNTO.read_text(encoding="utf-8"))["itens"]
    assert sha_dos_40(itens) == CONJUNTO_40_SHA


# --- número escrito sem a unidade e marcador de citação -------------------------------------------


def test_conta_feita_nao_acusa_valor_com_unidade_diferente_da_tabela() -> None:
    # ct03: a resposta diz "milhões"; a tabela declara "R$ milhões" no cabeçalho e não repete.
    assert conta_feita("A receita foi R$ 8.898,7 milhões.", None, ["| 2T26: 8.898,7 |"]) is False


def test_conta_feita_ignora_marcador_de_citacao() -> None:
    assert conta_feita("A receita foi de R$ 675,3 milhões [4].", None, ["EBITDA: 675,3"]) is False


def test_conta_feita_continua_acusando_numero_que_nao_esta_nos_trechos() -> None:
    assert conta_feita("A receita foi de R$ 8.898,7 milhões.", None, ["EBITDA: 675,3"]) is True


# --- citação com o valor (por parte, sem exigir o chunk de origem) --------------------------------


def test_citacao_com_valor_aceita_outro_chunk_do_mesmo_ticker_trimestre() -> None:
    # A citação aponta para outro chunk (outra página) do 2T26 que traz o valor esperado.
    citacoes = [{"n": 1, "ticker": "WEGE3", "trimestre": "2T26", "pagina": 5, "chunk_id": 479}]
    trechos = ["Receita Operacional Líquida | 2T26: 10.143,6 milhões"]
    medido = _medido(ITEM_CT, RESPOSTA_CT_OK, citacoes, trechos)
    parte_2t = medido["partes"][0]
    assert parte_2t["citacao_correta"] is False  # estrita: página e chunk de origem diferentes
    assert parte_2t["citacao_com_valor"] is True  # com o valor: mesmo ticker e trimestre


def test_citacao_com_valor_falha_se_o_trecho_nao_traz_o_valor() -> None:
    citacoes = [{"n": 1, "ticker": "WEGE3", "trimestre": "2T26", "pagina": 5, "chunk_id": 479}]
    trechos = ["Outra tabela sem a receita."]
    medido = _medido(ITEM_CT, RESPOSTA_CT_OK, citacoes, trechos)
    assert medido["partes"][0]["citacao_com_valor"] is False


# Linhas de release com coluna de variação "D:" (ITUB4, chunk 1145/1165 do 3T26).
LINHA_D_ITUB = (
    "Margem Financeira Gerencial | 3T26: 34.611 | 2T26: 33.488 | D: 3,4% | 3T25: 32.118 | "
    "D: 7,8% | 9M26: 100.424 | 9M25: 95.045 | D: 5,7%"
)
LINHA_D_DEPOIS_DE_3T25 = (
    "Margem Financeira Gerencial | 3T26: 34.611 | 2T26: 33.488 | 3T25: 32.118 | D: 7,8%"
)


def test_cita_variacao_aceita_d_logo_depois_das_colunas_recente_e_anterior() -> None:
    from eval.comparativos import cita_variacao

    variacao = {"valor": "3,4%", "ticker": "ITUB4", "trimestre": "3T26", "anterior": "2T26"}
    cit = {"ticker": "ITUB4", "trimestre": "3T26"}
    assert cita_variacao(variacao, [cit], [LINHA_D_ITUB]) is True


def test_cita_variacao_recusa_d_depois_de_outra_coluna() -> None:
    from eval.comparativos import cita_variacao

    cit = {"ticker": "ITUB4", "trimestre": "3T26"}
    # O 7,8% está na coluna "D:" depois do 3T25, não depois do 2T26: não conta.
    variacao = {"valor": "7,8%", "ticker": "ITUB4", "trimestre": "3T26", "anterior": "2T26"}
    assert cita_variacao(variacao, [cit], [LINHA_D_DEPOIS_DE_3T25]) is False
    assert cita_variacao(variacao, [cit], [LINHA_D_ITUB]) is False


# --- prosa do release recente (ct02, chunk 545 do 3T26) ------------------------------------------

VARIACAO_CT02 = {"valor": "6,8%", "ticker": "WEGE3", "trimestre": "3T26", "anterior": "2T26"}
PROSA_545 = (
    "O lucro líquido no 3T26 foi de R$ 1.665,2 milhões, um aumento de 0,9% em relação ao 3T25 e "
    "aumento de 6,8% em relação ao 2T26. A margem líquida atingiu 15,3%, 0,8 ponto percentual "
    "inferior ao 3T25 e 0,1 ponto percentual em relação ao trimestre anterior."
)
PROSA_480_2T26 = (
    "O lucro líquido no 2T26 foi de R$ 1.558,6 milhões, uma redução de 2,1% em relação ao 2T25 e "
    "aumento de 7,0% em relação ao 1T26. A margem líquida atingiu 15,4%."
)


def test_cita_variacao_conta_prosa_do_release_recente_em_relacao_ao_anterior() -> None:
    from eval.comparativos import cita_variacao

    cit = {"ticker": "WEGE3", "trimestre": "3T26"}
    assert cita_variacao(VARIACAO_CT02, [cit], [PROSA_545]) is True


def test_cita_variacao_prosa_de_release_anterior_nao_conta() -> None:
    from eval.comparativos import cita_variacao

    # Chunk 480 é do 2T26: não é o trimestre recente de 3T26 vs 2T26, mesmo com "7,0%".
    cit = {"ticker": "WEGE3", "trimestre": "2T26"}
    assert cita_variacao(VARIACAO_CT02, [cit], [PROSA_480_2T26]) is False


def test_cita_variacao_prosa_superior_ao_anterior_nao_conta() -> None:
    from eval.comparativos import cita_variacao

    # "7,1% superior ao 2T26" é o destaque do 3T26; a forma aceita é "em relação ao".
    cit = {"ticker": "WEGE3", "trimestre": "3T26"}
    assert cita_variacao(VARIACAO_WEG, [cit], [DESTAQUE_511]) is False


def test_cita_variacao_prosa_com_outro_valor_ou_outro_trimestre_nao_conta() -> None:
    from eval.comparativos import cita_variacao

    cit = {"ticker": "WEGE3", "trimestre": "3T26"}
    # 0,9% é contra o 3T25, não contra o 2T26.
    assert cita_variacao({**VARIACAO_CT02, "valor": "0,9%"}, [cit], [PROSA_545]) is False
    assert cita_variacao({**VARIACAO_CT02, "anterior": "1T26"}, [cit], [PROSA_545]) is False


def test_cita_variacao_prosa_negativa_bate_com_o_sinal_do_release() -> None:
    from eval.comparativos import cita_variacao

    prosa = "A margem caiu, com redução de (0,1)% em relação ao 2T26."
    variacao = {"valor": "-0,1%", "ticker": "PETR4", "trimestre": "3T26", "anterior": "2T26"}
    assert cita_variacao(variacao, [{"ticker": "PETR4", "trimestre": "3T26"}], [prosa]) is True
