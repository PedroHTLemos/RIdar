"""Compara a busca vetorial, o full-text e o híbrido (RRF) nos itens que devem responder.

Não chama DeepSeek nem gera embedding: usa o cache de embeddings das perguntas, o Postgres local e
as funções de busca do /ask (buscar_trechos e search_chunks_fts). Itens que a checagem da base
recusa antes da busca não entram (são os 'devem recusar'). Por isso, a conta é só de recuperação.

Medição: a busca roda com profundidade 40 para achar a posição de cada trecho de origem. A
latência é medida com k=8 (o top_k do /ask), em 5 repetições por item; o p50 e o p95 são sobre
as 5 x 26 amostras de cada configuração.

Uso: uv run python -m eval.comparar_busca
"""

import datetime as dt
import hashlib
import json
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eval.gerar_conjunto import garantir_banco_local
from eval.metricas import hit_at_k, percentil
from eval.rodar import (
    CACHE_EMBEDDINGS,
    CONJUNTO,
    RESULTADOS,
    CacheEmbeddings,
    _commit,
    carregar_itens,
)
from eval.varrer import EmbeddingAusente, SemEmbedding
from ridar.core.config import get_settings
from ridar.core.db import get_engine
from ridar.rag.empresas import nomes_b3
from ridar.rag.fts import montar_consulta
from ridar.rag.query import NomeEmpresa, Quarter, QueryFilters, resolve_filters
from ridar.rag.search import ConfigBusca, Hit, buscar_trechos, search_chunks, search_chunks_fts
from ridar.rag.service import load_companies, load_knowledge_base

K_FINAL = 8  # top_k do /ask
PROFUNDIDADE = 40  # ranking medido, para achar posições
REPETICOES = 5
KS_RRF = (20, 60)
POOLS = (20, 40)


@dataclass(frozen=True)
class Configuracao:
    nome: str
    modo: str  # "vetorial" | "fts" | "hibrida"
    pool: int = 0
    k_rrf: int = 0


CONFIGURACOES: tuple[Configuracao, ...] = (
    Configuracao("vetorial", "vetorial"),
    Configuracao("fts", "fts"),
    *(
        Configuracao(f"hibrida k_rrf={r} pool={p}", "hibrida", pool=p, k_rrf=r)
        for r in KS_RRF
        for p in POOLS
    ),
)


@dataclass(frozen=True)
class Item:
    id: str
    pergunta: str
    filtros: QueryFilters
    vetor: list[float]
    chunk_id: int
    ticker: str
    trimestre: str
    pagina: int


def _recuperar(
    session: Session,
    item: Item,
    cfg: Configuracao,
    k: int,
    nomes: tuple[NomeEmpresa, ...],
    modelo: str,
) -> tuple[list[Hit], float | None]:
    """Hits da configuração (até k) e a similaridade vetorial do 1º trecho (o que a recusa usa)."""
    if cfg.modo == "vetorial":
        hits = search_chunks(
            session, query_vector=item.vetor, embedding_model=modelo, filters=item.filtros, k=k
        )
        return hits, hits[0].similarity if hits else None
    if cfg.modo == "fts":
        hits = search_chunks_fts(
            session,
            query_vector=item.vetor,
            embedding_model=modelo,
            consulta=montar_consulta(item.pergunta, nomes=nomes),
            filters=item.filtros,
            k=k,
        )
        return hits, None
    busca = buscar_trechos(
        session,
        query_vector=item.vetor,
        pergunta=item.pergunta,
        nomes=nomes,
        embedding_model=modelo,
        filters=item.filtros,
        k=k,
        config=ConfigBusca(modo="hibrida", pool=cfg.pool, k_rrf=cfg.k_rrf),
    )
    return busca.hits, busca.similaridade_topo


def _recuperados(hits: Sequence[Hit]) -> list[dict[str, object]]:
    return [
        {
            "chunk_id": h.chunk_id,
            "ticker": h.ticker,
            "trimestre": Quarter(h.fiscal_year, h.fiscal_quarter).label,
            "pagina": h.page,
        }
        for h in hits
    ]


def posicao_da_origem(item: Item, hits: Sequence[Hit]) -> int | None:
    """Posição (1-based) do chunk de origem na lista, ou None se não está na profundidade."""
    return hit_at_k(
        item.chunk_id, item.ticker, item.trimestre, item.pagina, _recuperados(hits)
    ).posicao


def regressoes(base: dict[str, bool], outra: dict[str, bool]) -> list[str]:
    """Itens que acertam na base e deixam de acertar na outra configuração."""
    return sorted(i for i, ok in base.items() if ok and not outra.get(i, False))


def ganhos(base: dict[str, bool], outra: dict[str, bool]) -> list[str]:
    """Itens que não acertam na base e passam a acertar na outra configuração."""
    return sorted(i for i, ok in outra.items() if ok and not base.get(i, False))


def tokens_medios(trechos_por_item: Sequence[Sequence[Hit]], k: int) -> float:
    """Mesmo estimador do varrer.py: caracteres dos k trechos / 4, sem o prompt de sistema."""
    if not trechos_por_item:
        return 0.0
    total = sum(sum(len(h.content) for h in hits[:k]) / 4 for hits in trechos_por_item)
    return round(total / len(trechos_por_item), 1)


def _mesmo_topo(referencia: dict[str, float | None], outra: dict[str, float | None]) -> bool:
    """A recusa usa o top-1 vetorial: ele tem que ser o mesmo em todas as configurações."""
    return all(outra.get(i) == v for i, v in referencia.items())


class _SemEmbedder:
    """Nenhum embedding novo: se o cache não tiver a pergunta, a comparação para."""

    def embed_query(self, text: str) -> list[float]:
        raise EmbeddingAusente(text)


def _carregar_itens_busca(
    engine: Engine,
    cache: CacheEmbeddings,
    modelo: str,
) -> list[Item]:
    with Session(engine) as session:
        companies = load_companies(session)
        conhecimento = load_knowledge_base(session)
    nomes = nomes_b3()
    itens: list[Item] = []
    faltam: list[str] = []
    for raw in carregar_itens(None):
        if raw["deve_recusar"]:
            continue
        filtros = resolve_filters(
            raw["pergunta"], ticker=None, quarter=None, companies=companies, nomes=nomes
        )
        if conhecimento.check(filtros) is not None:
            raise SystemExit(f"{raw['id']}: a checagem da base recusa um item que deve responder")
        try:
            vetor = cache.embed_query(raw["pergunta"])
        except EmbeddingAusente:
            faltam.append(str(raw["id"]))
            continue
        itens.append(
            Item(
                id=str(raw["id"]),
                pergunta=str(raw["pergunta"]),
                filtros=filtros,
                vetor=vetor,
                chunk_id=int(raw["chunk_id"]),
                ticker=str(raw["ticker"]),
                trimestre=str(raw["trimestre"]),
                pagina=int(raw["pagina"]),
            )
        )
    if faltam:
        raise SemEmbedding(faltam)
    return itens


def _medir(
    engine: Engine,
    itens: Sequence[Item],
    cfg: Configuracao,
    nomes: tuple[NomeEmpresa, ...],
    modelo: str,
) -> tuple[list[float], dict[str, list[Hit]], dict[str, float | None]]:
    """Latências (ms, k=8, 5 repetições por item), hits profundos e top-1 vetorial por item."""
    latencias: list[float] = []
    profundos: dict[str, list[Hit]] = {}
    topos: dict[str, float | None] = {}
    for item in itens:
        for _ in range(REPETICOES):
            with Session(engine) as session, session.begin():
                t0 = time.perf_counter()
                _recuperar(session, item, cfg, K_FINAL, nomes, modelo)
                latencias.append((time.perf_counter() - t0) * 1000)
        with Session(engine) as session, session.begin():
            hits, topo = _recuperar(session, item, cfg, PROFUNDIDADE, nomes, modelo)
        profundos[item.id] = hits
        topos[item.id] = topo
    return latencias, profundos, topos


def rodar_comparacao(itens: Sequence[Item], engine: Engine, modelo: str) -> dict[str, Any]:
    nomes = nomes_b3()
    # Aquecimento: a primeira consulta de cada modo paga a carga do plano e do cache do Postgres.
    for cfg in CONFIGURACOES:
        _medir(engine, itens[:1], cfg, nomes, modelo)

    resultados: dict[str, dict[str, Any]] = {}
    for cfg in CONFIGURACOES:
        latencias, profundos, topos = _medir(engine, itens, cfg, nomes, modelo)
        resultados[cfg.nome] = {
            "cfg": cfg,
            "latencias": latencias,
            "profundos": profundos,
            "topos": topos,
        }

    base = resultados["vetorial"]
    posicoes: dict[str, dict[str, int | None]] = {}
    estritos8: dict[str, dict[str, bool]] = {}
    estritos4: dict[str, dict[str, bool]] = {}
    paginas8: dict[str, dict[str, bool]] = {}
    for nome, r in resultados.items():
        posicoes[nome] = {}
        estritos8[nome], estritos4[nome], paginas8[nome] = {}, {}, {}
        for item in itens:
            hits = r["profundos"][item.id]
            pos = posicao_da_origem(item, hits)
            posicoes[nome][item.id] = pos
            estritos8[nome][item.id] = pos is not None and pos <= K_FINAL
            estritos4[nome][item.id] = pos is not None and pos <= 4
            paginas8[nome][item.id] = hit_at_k(
                item.chunk_id,
                item.ticker,
                item.trimestre,
                item.pagina,
                _recuperados(hits[:K_FINAL]),
            ).pagina

    tabela: list[dict[str, Any]] = []
    for nome, r in resultados.items():
        amostras = r["latencias"]
        topo_base = base["topos"]
        tabela.append(
            {
                "config": nome,
                "hit_at_8_estrito": sum(estritos8[nome].values()),
                "hit_at_8_pagina": sum(paginas8[nome].values()),
                "hit_at_4_estrito": sum(estritos4[nome].values()),
                "regressoes": regressoes(estritos8["vetorial"], estritos8[nome]),
                "ganhos": ganhos(estritos8["vetorial"], estritos8[nome]),
                "latencia_p50_ms": round(percentil(amostras, 50) or 0.0, 2),
                "latencia_p95_ms": round(percentil(amostras, 95) or 0.0, 2),
                "tokens_medios_estimados": tokens_medios(
                    [r["profundos"][i.id] for i in itens], K_FINAL
                ),
                # O FTS puro não tem top-1 vetorial: a pergunta não se aplica a ele.
                "recusa_inalterada": (
                    None if r["cfg"].modo == "fts" else _mesmo_topo(topo_base, r["topos"])
                ),
            }
        )
    return {"tabela": tabela, "posicoes": posicoes, "itens": [i.id for i in itens]}


def _sim_nao(valor: bool | None) -> str:
    if valor is None:
        return "n/a"
    return "sim" if valor else "não"


def markdown(rel: dict[str, Any]) -> str:
    cab = rel["cabecalho"]
    partes = [
        "# Busca vetorial, full-text e híbrida",
        "",
        "| campo | valor |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in cab.items()),
        "",
        "Sem chamada ao DeepSeek nem embedding novo. Itens: os que devem responder, com a checagem",
        "da base aprovada. hit@8 e hit@4 estritos: o chunk de origem está nas primeiras posições.",
        "hit@8 por página: algum trecho do top-8 é da mesma página e documento.",
        "Regressão: acerta hit@8 estrito na vetorial e não acerta na configuração.",
        "Latência: busca no Postgres local com k=8. p50 e p95 sobre as 5 repetições de cada item.",
        "Tokens estimados: caracteres dos 8 trechos / 4, média por pergunta.",
        "",
        "## Resumo",
        "",
        "| configuração | hit@8 estrito | hit@8 página | hit@4 estrito | regressões | ganhos "
        "| latência p50 (ms) | latência p95 (ms) | tokens médios | recusa inalterada |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for t in rel["tabela"]:
        partes.append(
            f"| {t['config']} | {t['hit_at_8_estrito']} | {t['hit_at_8_pagina']} | "
            f"{t['hit_at_4_estrito']} | {len(t['regressoes'])} | {len(t['ganhos'])} | "
            f"{t['latencia_p50_ms']:.2f} | {t['latencia_p95_ms']:.2f} | "
            f"{t['tokens_medios_estimados']:.0f} | {_sim_nao(t['recusa_inalterada'])} |"
        )
    partes += ["", "## Regressões e ganhos (contra a vetorial)", ""]
    for t in rel["tabela"][1:]:
        partes.append(
            f"- {t['config']}: regressões {', '.join(t['regressoes']) or 'nenhuma'}; "
            f"ganhos {', '.join(t['ganhos']) or 'nenhum'}"
        )
    partes += ["", "## Posição do trecho de origem por item", ""]
    nomes = [t["config"] for t in rel["tabela"]]
    partes.append("| item | " + " | ".join(nomes) + " |")
    partes.append("|---|" + "---|" * len(nomes))
    for item_id in rel["itens"]:
        celulas = []
        for nome in nomes:
            pos = rel["posicoes"][nome][item_id]
            celulas.append("fora dos 40" if pos is None else str(pos))
        partes.append(f"| {item_id} | " + " | ".join(celulas) + " |")
    return "\n".join(partes) + "\n"


def main() -> int:
    settings = get_settings()
    engine = get_engine()
    garantir_banco_local(engine.url)
    modelo = f"{settings.gemini_embedding_model}@{settings.embedding_dimensions}"
    cache = CacheEmbeddings(_SemEmbedder(), CACHE_EMBEDDINGS, modelo)
    try:
        itens = _carregar_itens_busca(engine, cache, modelo)
    except SemEmbedding as exc:
        print(f"parado: {exc}. Nenhum embedding novo foi gerado.", file=sys.stderr)
        return 1

    dados = rodar_comparacao(itens, engine, modelo)
    cab = {
        "tipo": "busca",
        "data": dt.date.today().isoformat(),
        "commit": _commit(),
        "modelo_embedding": modelo,
        "conjunto_sha256": hashlib.sha256(CONJUNTO.read_bytes()).hexdigest(),
        "itens": len(itens),
        "chamadas_api": 0,
        "custo_usd": 0,
        "k_final": K_FINAL,
        "profundidade_medida": PROFUNDIDADE,
        "repeticoes_latencia": REPETICOES,
        "grade_hibrida": f"k_rrf {KS_RRF}, pool {POOLS}",
    }
    rel = {"cabecalho": cab, **dados}
    base = RESULTADOS / f"{cab['data']}-{cab['commit']}-busca"
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    base.with_suffix(".json").write_text(
        json.dumps(rel, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    md = markdown(rel)
    base.with_suffix(".md").write_text(md, encoding="utf-8")
    print(md)
    print(f"arquivos: {base.with_suffix('.md')} e {base.with_suffix('.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
