"""Calibragem da estimativa de tokens da entrada (reserva do orçamento da demo).

Para cada item respondido das rodadas, compara a entrada real (tokens de entrada gravados pelo
DeepSeek) com a estimativa. Nos itens simples, a mensagem é reconstruída com os trechos
recuperados e os textos do banco; nos comparativos, usa-se a estimativa gravada na rodada
(chars // 3 + 1), de onde se tira o número de caracteres.

Uso (no backend, com o banco local de pé):
    uv run python -m eval.calibragem 2026-12-08-2586d51-v3-filtro-empresa \\
        2026-12-08-d33c2a3-v3-comparacoes
"""

import json
import math
import statistics
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ridar.core.db import get_engine
from ridar.db.models import Chunk
from ridar.rag.prompt import Excerpt, build_messages
from ridar.rag.service import TOKENS_POR_CARACTERE

RESULTADOS = Path(__file__).parent / "results"


@dataclass(frozen=True)
class Amostra:
    run: str
    item: str
    real: int
    caracteres: int


def estimativa_antiga(caracteres: int) -> int:
    """A fórmula usada até esta calibragem: um token a cada três caracteres, mais um."""
    return caracteres // 3 + 1


def razao(estimado: int, real: int) -> float:
    """Estimado sobre real: 1,0 ou mais quando a estimativa cobre a entrada inteira."""
    return estimado / real


def resumo(razoes: Iterable[float]) -> dict[str, float]:
    valores = list(razoes)
    return {
        "minimo": min(valores),
        "mediana": statistics.median(valores),
        "maximo": max(valores),
    }


def tokens_por_caractere_medido(amostras: Iterable[Amostra]) -> float:
    """Maior razão entre entrada real e caracteres: é o fator que a estimativa precisa cobrir."""
    return max(a.real / a.caracteres for a in amostras)


def _textos(ids: list[int]) -> dict[int, tuple[str, str]]:
    if not ids:
        return {}
    with Session(get_engine()) as session:
        rows = session.execute(
            select(Chunk.id, Chunk.content, Chunk.kind).where(Chunk.id.in_(ids))
        ).all()
    return {int(i): (str(c), str(k)) for i, c, k in rows}


def _caracteres_simples(registro: dict[str, Any]) -> int:
    recuperados = registro["recuperados"]
    textos = _textos([r["chunk_id"] for r in recuperados])
    excerpts = [
        Excerpt(
            n=n,
            ticker=r["ticker"],
            quarter=r["trimestre"],
            page=r["pagina"],
            kind=textos[r["chunk_id"]][1],
            content=textos[r["chunk_id"]][0],
        )
        for n, r in enumerate(recuperados, start=1)
    ]
    mensagens = build_messages(registro["pergunta"], excerpts)
    return sum(len(m["content"]) for m in mensagens)


def amostras(runs: Iterable[str]) -> list[Amostra]:
    """Itens respondidos (com chamada ao modelo) das rodadas informadas."""
    saida: list[Amostra] = []
    for run in runs:
        dados = json.loads((RESULTADOS / f"{run}.json").read_text(encoding="utf-8"))
        for r in dados["itens"]:
            tokens = r.get("tokens") or {}
            if r["recusou"] or not tokens.get("entrada"):
                continue
            if r["tipo"].startswith("comparacao"):
                gravada = tokens.get("estimada_entrada")
                if gravada is None:
                    continue
                caracteres = 3 * (gravada - 1)
            else:
                caracteres = _caracteres_simples(r)
            saida.append(Amostra(run, r["id"], int(tokens["entrada"]), caracteres))
    return saida


def relatorio(amostras_: list[Amostra]) -> str:
    antes = resumo(razao(estimativa_antiga(a.caracteres), a.real) for a in amostras_)
    depois = resumo(
        razao(math.ceil(a.caracteres * TOKENS_POR_CARACTERE), a.real) for a in amostras_
    )
    cobertos = sum(math.ceil(a.caracteres * TOKENS_POR_CARACTERE) >= a.real for a in amostras_)
    linhas = [
        f"itens respondidos: {len(amostras_)}",
        f"fator medido (tokens por caractere, maior): {tokens_por_caractere_medido(amostras_):.3f}",
        "estimado / real, antes (chars // 3 + 1): "
        f"mín {antes['minimo']:.3f} · mediana {antes['mediana']:.3f} · máx {antes['maximo']:.3f}",
        "estimado / real, depois (chars x "
        f"{TOKENS_POR_CARACTERE}): mín {depois['minimo']:.3f} · mediana {depois['mediana']:.3f} "
        f"· máx {depois['maximo']:.3f}",
        f"estimativa maior ou igual ao real: {cobertos}/{len(amostras_)} (nova fórmula)",
    ]
    return "\n".join(linhas)


def main(argv: list[str]) -> int:
    print(relatorio(amostras(argv)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
