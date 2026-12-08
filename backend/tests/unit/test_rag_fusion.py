"""Reciprocal Rank Fusion: função pura, sem banco."""

import pytest

from ridar.rag.fusion import fundir_rrf


def test_item_so_em_uma_lista_entra_com_uma_parcela() -> None:
    # k_rrf=60: 1 -> 1/61, 2 -> 1/62, 3 -> 1/61 (só na 2ª lista, posição 1).
    # 1 e 3 empatam; desempate pelo menor id.
    assert fundir_rrf([[1, 2], [3]], k_rrf=60, pool=10, limite=10) == [1, 3, 2]


def test_item_nas_duas_listas_sobe_sobre_o_topo_de_uma_so() -> None:
    # 1: 1/61 + 1/62 ≈ 0,03252. 3: 1/63 + 1/61 ≈ 0,03226. 2: 1/62 ≈ 0,01613.
    assert fundir_rrf([[1, 2, 3], [3, 1]], k_rrf=60, pool=10, limite=10) == [1, 3, 2]


def test_empate_de_score_desempata_pelo_id() -> None:
    assert fundir_rrf([[7], [3]], k_rrf=60, pool=10, limite=10) == [3, 7]


def test_pool_corta_cada_lista_antes_da_soma() -> None:
    # Com pool=2, o trecho na posição 3 não conta: só 1 e 2 entram.
    assert fundir_rrf([[1, 2, 3]], k_rrf=60, pool=2, limite=10) == [1, 2]


def test_pool_maior_que_limite_devolve_so_o_limite() -> None:
    assert fundir_rrf([[1, 2, 3, 4]], k_rrf=60, pool=40, limite=2) == [1, 2]


def test_pool_e_o_mesmo_para_as_duas_listas() -> None:
    # Com pool=2 cada lista conta só as duas primeiras: 3 e 9 ficam de fora.
    assert fundir_rrf([[1, 2, 3], [4, 5, 9]], k_rrf=60, pool=2, limite=10) == [1, 4, 2, 5]


def test_listas_vazias_devolvem_lista_vazia() -> None:
    assert fundir_rrf([], k_rrf=60, pool=10, limite=5) == []
    assert fundir_rrf([[], []], k_rrf=60, pool=10, limite=5) == []


def test_id_repetido_na_mesma_lista_conta_so_na_primeira_posicao() -> None:
    # 1 aparece nas posições 1 e 2: conta só 1/61. 2 fica com 1/63 e vem depois.
    assert fundir_rrf([[1, 1, 2]], k_rrf=60, pool=10, limite=10) == [1, 2]


def test_uma_lista_com_um_item_so_pelo_score_da_posicao() -> None:
    assert fundir_rrf([[5]], k_rrf=60, pool=10, limite=10) == [5]


@pytest.mark.parametrize(
    ("k_rrf", "pool", "limite"),
    [(0, 10, 5), (60, 0, 5), (60, 10, 0)],
)
def test_parametros_invalidos_levantam_erro(k_rrf: int, pool: int, limite: int) -> None:
    with pytest.raises(ValueError):
        fundir_rrf([[1]], k_rrf=k_rrf, pool=pool, limite=limite)
