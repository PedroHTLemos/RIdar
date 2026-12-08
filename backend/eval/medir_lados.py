"""Mede só a busca por lado, sem chamar o LLM nem o Gemini: usa o cache de embeddings.

Para cada parte dos itens comparativos, a busca roda filtrada por ticker e trimestre do lado,
com k_lado 4, 6 e 8. Conta hit estrito (chunk de origem ou alternativa entre os k) e hit por
página (mesmo ticker, trimestre e página). Se faltar embedding no cache, para com erro.

Uso: uv run python -m eval.medir_lados [--ks 4,6,8]
"""

import argparse
import sys
from collections.abc import Sequence
from typing import Any

import yaml
from sqlalchemy.orm import Session

from eval.rodar import CACHE_EMBEDDINGS, CONJUNTO, CacheEmbeddings
from ridar.core.config import get_settings
from ridar.core.db import get_engine
from ridar.rag.query import Quarter, QueryFilters
from ridar.rag.search import search_chunks

TIPOS_COMPARATIVOS = ("comparacao_trimestre", "comparacao_empresa", "comparacao_parcial")


class EmbeddingAusenteError(Exception):
    pass


class EmbeddingAusente:
    def embed_query(self, text: str) -> list[float]:
        raise EmbeddingAusenteError(text)


def _quarter(label: str) -> Quarter:
    return Quarter(2000 + int(label[2:]), int(label[0]))


def medir(ks: Sequence[int]) -> dict[int, dict[str, Any]]:
    settings = get_settings()
    modelo = f"{settings.gemini_embedding_model}@{settings.embedding_dimensions}"
    cache = CacheEmbeddings(EmbeddingAusente(), CACHE_EMBEDDINGS, modelo)
    itens = [
        i
        for i in yaml.safe_load(CONJUNTO.read_text(encoding="utf-8"))["itens"]
        if i["tipo"] in TIPOS_COMPARATIVOS
    ]
    engine = get_engine()
    resultado: dict[int, dict[str, Any]] = {}
    # Sem embedding no cache, o item fica de fora: medir não chama o Gemini.
    sem_cache: list[str] = []
    medíveis: list[dict[str, Any]] = []
    for item in itens:
        try:
            cache.embed_query(item["pergunta"])
            medíveis.append(item)
        except EmbeddingAusenteError:
            sem_cache.append(item["id"])
    itens = medíveis
    for k in ks:
        estrito = pagina = total = chars = 0
        top1: list[float] = []
        por_parte: list[str] = []
        for item in itens:
            vetor = cache.embed_query(item["pergunta"])
            for parte in item["partes"]:
                filtros = QueryFilters(
                    ticker=parte["ticker"],
                    quarter=_quarter(parte["trimestre"]),
                    out_of_scope=False,
                )
                with Session(engine) as session, session.begin():
                    hits = search_chunks(
                        session,
                        query_vector=vetor,
                        embedding_model=modelo,
                        filters=filtros,
                        k=k,
                    )
                alvos = [parte, *parte.get("alternativas", [])]
                ids = {a["chunk_id"] for a in alvos}
                paginas = {a["pagina"] for a in alvos}
                ok_estrito = any(h.chunk_id in ids for h in hits)
                ok_pagina = any(h.page in paginas for h in hits)
                total += 1
                estrito += ok_estrito
                pagina += ok_pagina
                chars += sum(len(h.content) for h in hits)
                if hits:
                    top1.append(hits[0].similarity)
                por_parte.append(
                    f"{item['id']} {parte['ticker']} {parte['trimestre']}: "
                    f"{'sim' if ok_estrito else 'não'}/{'sim' if ok_pagina else 'não'}"
                )
        resultado[k] = {
            "partes": total,
            "estrito": estrito,
            "pagina": pagina,
            "chars_medios_por_parte": chars / total if total else 0,
            "tokens_estimados_por_parte": chars / total / 3 if total else 0,
            "detalhe": por_parte,
            "sem_cache": sem_cache,
            "top1_minimo": min(top1) if top1 else None,
        }
    return resultado


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mede a busca por lado (sem custo).")
    parser.add_argument("--ks", default="4,6,8")
    args = parser.parse_args(argv)
    ks = [int(x) for x in args.ks.split(",")]
    for k, r in medir(ks).items():
        print(
            f"k_lado={k}: hit estrito {r['estrito']}/{r['partes']}, "
            f"por página {r['pagina']}/{r['partes']}, "
            f"tokens estimados por parte ~{r['tokens_estimados_por_parte']:.0f}, "
            f"menor top-1 de parte {r['top1_minimo']:.3f}, sem cache: {r['sem_cache']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
