"""Montagem da consulta full-text: OR dos lexemas, sem stopwords e sem os termos de filtro."""

from ridar.rag.fts import montar_consulta
from ridar.rag.query import NomeEmpresa

MAGALU = NomeEmpresa(ticker="MGLU3", aliases=("Magalu",), modo="nome")
PETROBRAS = NomeEmpresa(ticker="PETR4", aliases=("Petrobras",), modo="nome")
NOMES = (MAGALU, PETROBRAS)


def test_consulta_e_or_dos_lexemas_sem_stopwords_nem_filtros() -> None:
    consulta = montar_consulta("Qual foi a receita líquida da Magalu no 3T26?", nomes=NOMES)
    assert consulta == "'receita' | 'líquida'"


def test_codigo_de_ticker_sai_da_consulta() -> None:
    assert montar_consulta("Qual o lucro da MGLU3 no 3T26?", nomes=NOMES) == "'lucro'"


def test_trimestre_por_extenso_sai_da_consulta() -> None:
    consulta = montar_consulta("Qual foi o lucro no terceiro trimestre de 2026?", nomes=NOMES)
    assert consulta == "'lucro'"


def test_nome_de_empresa_sai_mas_palavra_parecida_nao() -> None:
    # 'petróleo' é palavra do conteúdo; só o alias 'Petrobras' é tirado.
    consulta = montar_consulta("Petrobras produziu petróleo no 2T26?", nomes=NOMES)
    assert consulta == "'produziu' | 'petróleo'"


def test_pergunta_so_com_stopwords_devolve_vazio() -> None:
    assert montar_consulta("Qual foi o que é?", nomes=NOMES) == ""


def test_pergunta_so_com_filtros_devolve_vazio() -> None:
    assert montar_consulta("Magalu 3T26", nomes=NOMES) == ""


def test_pergunta_vazia_devolve_vazio() -> None:
    assert montar_consulta("", nomes=NOMES) == ""


def test_termos_repetidos_entram_uma_vez_na_ordem_da_pergunta() -> None:
    assert montar_consulta("receita líquida, receita líquida", nomes=NOMES) == (
        "'receita' | 'líquida'"
    )


def test_pontuacao_e_digitos_nao_entram_na_consulta() -> None:
    # Só letras entram: aspas, sinais e números não chegam ao tsquery.
    assert montar_consulta('Qual o "lucro" de 8.943,6?', nomes=NOMES) == "'lucro'"
