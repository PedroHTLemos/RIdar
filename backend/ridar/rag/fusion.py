"""Fusão de rankings por Reciprocal Rank Fusion (RRF). Função pura, sem banco nem rede.

score(d) = soma sobre as listas de 1 / (k_rrf + posição(d)), com posição 1-based. Cada lista é
cortada no pool antes da soma: um trecho fora do pool de uma lista não ganha nada dela.
Empate de score: quem tem a melhor posição em alguma lista vem primeiro; depois, o id.
"""

from collections.abc import Sequence


def fundir_rrf(
    listas: Sequence[Sequence[int]],
    *,
    k_rrf: int,
    pool: int,
    limite: int,
) -> list[int]:
    """Ids fundidos, do melhor para o pior, com no máximo `limite` itens."""
    if k_rrf < 1 or pool < 1 or limite < 1:
        raise ValueError("k_rrf, pool e limite devem ser maiores que zero")
    scores: dict[int, float] = {}
    melhor: dict[int, int] = {}
    for lista in listas:
        vistos: set[int] = set()
        for posicao, id_ in enumerate(lista[:pool], start=1):
            if id_ in vistos:  # um id repetido na mesma lista conta só na primeira posição
                continue
            vistos.add(id_)
            scores[id_] = scores.get(id_, 0.0) + 1.0 / (k_rrf + posicao)
            melhor[id_] = min(melhor.get(id_, posicao), posicao)
    ordenados = sorted(scores, key=lambda i: (-scores[i], melhor[i], i))
    return ordenados[:limite]
