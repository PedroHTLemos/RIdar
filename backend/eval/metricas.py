"""Métricas da avaliação. Funções puras: recebem os registros de cada item e devolvem números."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Acerto:
    estrito: bool  # o chunk de origem está entre os k recuperados
    pagina: bool  # algum trecho recuperado é da mesma página e documento
    posicao: int | None  # posição (1-based) do primeiro acerto estrito


def hit_at_k(
    chunk_id: int | None,
    ticker: str | None,
    trimestre: str | None,
    pagina: int | None,
    recuperados: Sequence[dict[str, object]],
) -> Acerto:
    """`recuperados` na ordem da busca, cada um com chunk_id, ticker, trimestre e pagina."""
    posicao: int | None = None
    estrito = False
    pagina_ok = False
    for i, r in enumerate(recuperados, start=1):
        if chunk_id is not None and r["chunk_id"] == chunk_id:
            estrito = True
            if posicao is None:
                posicao = i
        if r["ticker"] == ticker and r["trimestre"] == trimestre and r["pagina"] == pagina:
            pagina_ok = True
    return Acerto(estrito=estrito, pagina=pagina_ok, posicao=posicao)


@dataclass(frozen=True)
class MatrizRecusa:
    recusou_correto: int  # devia recusar e recusou
    recusou_indevido: int  # devia responder e recusou
    respondeu_indevido: int  # devia recusar e respondeu
    respondeu_correto: int  # devia responder e respondeu
    motivo_certo: int  # recusas corretas com o motivo esperado

    @property
    def recusas_esperadas(self) -> int:
        return self.recusou_correto + self.respondeu_indevido


def matriz_recusa(casos: Sequence[tuple[bool, bool, str | None, str | None]]) -> MatrizRecusa:
    """Cada caso: (deve_recusar, recusou, motivo_obtido, motivo_esperado)."""
    rc = ri = pi = rr = mc = 0
    for deve, recusou, obtido, esperado in casos:
        if deve and recusou:
            rc += 1
            if obtido == esperado:
                mc += 1
        elif deve:
            pi += 1
        elif recusou:
            ri += 1
        else:
            rr += 1
    return MatrizRecusa(rc, ri, pi, rr, mc)


def percentil(valores: Sequence[float], p: float) -> float | None:
    """Percentil com interpolação linear (p em 0..100). None se não há valores."""
    if not valores:
        return None
    ordenados = sorted(valores)
    if len(ordenados) == 1:
        return float(ordenados[0])
    pos = (len(ordenados) - 1) * p / 100
    baixo = int(pos)
    alto = min(baixo + 1, len(ordenados) - 1)
    frac = pos - baixo
    return float(ordenados[baixo] + (ordenados[alto] - ordenados[baixo]) * frac)


def proporcao(acertos: int, total: int) -> float | None:
    return None if total == 0 else acertos / total
