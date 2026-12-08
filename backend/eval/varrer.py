"""Varredura do limiar de similaridade e do top-k da busca do /ask.

Não chama DeepSeek nem gera embedding: usa o cache de embeddings das perguntas, o Postgres
local e as mesmas funções do /ask (resolve_filters, KnowledgeBase.check, search_chunks).
A busca roda uma vez com K_MAXIMO; os k menores são prefixos do mesmo resultado.

Uso: uv run python -m eval.varrer
"""

import datetime as dt
import hashlib
import json
import statistics
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from eval.gerar_conjunto import garantir_banco_local
from eval.metricas import Acerto, hit_at_k
from eval.rodar import (
    CACHE_EMBEDDINGS,
    CONJUNTO,
    RESULTADOS,
    CacheEmbeddings,
    _commit,
    carregar_itens,
)
from ridar.core.config import get_settings
from ridar.core.db import get_engine
from ridar.rag.empresas import nomes_b3
from ridar.rag.query import (
    CompanyRef,
    KnowledgeBase,
    Quarter,
    QueryFilters,
    resolve_filters,
)
from ridar.rag.search import Hit, search_chunks
from ridar.rag.service import QueryEmbedder, load_companies, load_knowledge_base

LIMIARES = tuple(round(0.60 + 0.02 * i, 2) for i in range(9))  # 0,60 a 0,76
KS = (4, 6, 8, 10, 12)
K_MAXIMO = max(KS)
K_ATUAL = 8
LIMIAR_ATUAL = 0.68
LIMIAR_TOPO_BAIXO = 0.72
CARACTERES_POR_TOKEN = 4


class EmbeddingAusente(RuntimeError):
    """O cache não tem o embedding da pergunta. A varredura não gera embedding novo."""


class SemEmbedding(RuntimeError):
    def __init__(self, ids: list[str]) -> None:
        super().__init__(f"faltam embeddings no cache para: {ids}")
        self.ids = ids


@dataclass(frozen=True)
class Trecho:
    chunk_id: int
    ticker: str
    trimestre: str
    pagina: int
    similaridade: float
    caracteres: int


@dataclass(frozen=True)
class Origem:
    chunk_id: int | None
    ticker: str | None
    trimestre: str | None
    pagina: int | None


@dataclass(frozen=True)
class Caso:
    id: str
    tipo: str
    deve_recusar: bool
    recusa_antecipada: str | None  # recusa do filtro/checagem, antes da busca
    origem: Origem
    trechos: tuple[Trecho, ...] = ()

    @property
    def top1(self) -> float | None:
        return self.trechos[0].similaridade if self.trechos else None


def responde(caso: Caso, limiar: float) -> bool:
    """Chama o LLM: passou pela checagem e o 1º trecho atinge o limiar."""
    return caso.recusa_antecipada is None and caso.top1 is not None and caso.top1 >= limiar


def abaixo_do_limiar(caso: Caso, limiar: float) -> bool:
    return caso.recusa_antecipada is None and (caso.top1 is None or caso.top1 < limiar)


def acerto_no_k(caso: Caso, k: int) -> Acerto:
    recuperados: list[dict[str, object]] = [
        {"chunk_id": t.chunk_id, "ticker": t.ticker, "trimestre": t.trimestre, "pagina": t.pagina}
        for t in caso.trechos[:k]
    ]
    o = caso.origem
    return hit_at_k(o.chunk_id, o.ticker, o.trimestre, o.pagina, recuperados)


def tokens_estimados(caso: Caso, k: int) -> float:
    """Estimativa grosseira: caracteres dos k trechos / 4. Não inclui o prompt de sistema."""
    return sum(t.caracteres for t in caso.trechos[:k]) / CARACTERES_POR_TOKEN


def avaliar(casos: Sequence[Caso], limiar: float, k: int) -> dict[str, Any]:
    respondiveis = [c for c in casos if not c.deve_recusar]
    estritos = paginas = 0
    for c in respondiveis:
        if responde(c, limiar):
            a = acerto_no_k(c, k)
            estritos += int(a.estrito)
            paginas += int(a.pagina)
    chamadas = [c for c in casos if responde(c, limiar)]
    tokens = sum(tokens_estimados(c, k) for c in chamadas)
    return {
        "limiar": limiar,
        "k": k,
        "respondiveis": len(respondiveis),
        "hit_estrito": estritos,
        "hit_pagina": paginas,
        "recusas_indevidas": [c.id for c in respondiveis if abaixo_do_limiar(c, limiar)],
        "recusas_corretas": [c.id for c in casos if c.deve_recusar and abaixo_do_limiar(c, limiar)],
        "chamadas_flash": len(chamadas),
        "tokens_medios_por_pergunta": round(tokens / len(casos), 1) if casos else 0.0,
    }


def grade(casos: Sequence[Caso]) -> list[dict[str, Any]]:
    return [avaliar(casos, lim, k) for lim in LIMIARES for k in KS]


def _resumo(valores: list[float]) -> dict[str, float | int] | None:
    if not valores:
        return None
    return {
        "n": len(valores),
        "min": round(min(valores), 4),
        "mediana": round(statistics.median(valores), 4),
        "max": round(max(valores), 4),
    }


def _top1s(casos: Sequence[Caso]) -> list[float]:
    return [c.top1 for c in casos if c.top1 is not None]


def distribuicao(casos: Sequence[Caso]) -> dict[str, Any]:
    """Top-1 dos dois grupos que chegam à busca: devem responder x devem recusar."""
    na_busca = [c for c in casos if c.recusa_antecipada is None]
    return {
        "devem_responder": _resumo(_top1s([c for c in na_busca if not c.deve_recusar])),
        "devem_recusar_na_busca": _resumo(_top1s([c for c in na_busca if c.deve_recusar])),
        "recusas_antecipadas": {c.id: c.recusa_antecipada for c in casos if c.recusa_antecipada},
    }


def tabela(casos: Sequence[Caso]) -> list[dict[str, Any]]:
    """Itens com origem fora do top-8 ou top-1 abaixo de 0,72 (só os que chegam à busca)."""
    linhas: list[dict[str, Any]] = []
    for c in casos:
        if c.recusa_antecipada is not None or c.top1 is None:
            continue
        a = acerto_no_k(c, K_MAXIMO)
        fora_do_8 = c.origem.chunk_id is not None and (a.posicao is None or a.posicao > K_ATUAL)
        if not (fora_do_8 or c.top1 < LIMIAR_TOPO_BAIXO):
            continue
        sim_origem = next(
            (t.similaridade for t in c.trechos if t.chunk_id == c.origem.chunk_id), None
        )
        linhas.append(
            {
                "id": c.id,
                "tipo": c.tipo,
                "deve_recusar": c.deve_recusar,
                "top1": round(c.top1, 4),
                "origem_similaridade": None if sim_origem is None else round(sim_origem, 4),
                "origem_posicao": a.posicao if a.posicao is not None else "fora dos 12",
            }
        )
    return linhas


def coletar(
    itens: Sequence[dict[str, Any]],
    conhecimento: KnowledgeBase,
    companies: list[CompanyRef],
    cache: QueryEmbedder,
    buscar: Callable[[QueryFilters, list[float]], list[Hit]],
) -> list[Caso]:
    """Para cada item: mesmos filtros e checagem do /ask; busca com K_MAXIMO só se passou."""
    casos: list[Caso] = []
    faltam: list[str] = []
    for item in itens:
        origem = Origem(
            chunk_id=item.get("chunk_id"),
            ticker=item.get("ticker"),
            trimestre=item.get("trimestre"),
            pagina=item.get("pagina"),
        )
        id_ = str(item["id"])
        tipo = str(item["tipo"])
        deve_recusar = bool(item["deve_recusar"])
        filtros = resolve_filters(
            item["pergunta"], ticker=None, quarter=None, companies=companies, nomes=nomes_b3()
        )
        recusa = conhecimento.check(filtros)
        if recusa is not None:
            casos.append(Caso(id_, tipo, deve_recusar, recusa, origem))
            continue
        try:
            vetor = cache.embed_query(item["pergunta"])
        except EmbeddingAusente:
            faltam.append(item["id"])
            continue
        hits = buscar(filtros, vetor)
        trechos = tuple(
            Trecho(
                chunk_id=h.chunk_id,
                ticker=h.ticker,
                trimestre=Quarter(h.fiscal_year, h.fiscal_quarter).label,
                pagina=h.page,
                similaridade=h.similarity,
                caracteres=len(h.content),
            )
            for h in hits
        )
        casos.append(Caso(id_, tipo, deve_recusar, None, origem, trechos))
    if faltam:
        raise SemEmbedding(faltam)
    return casos


class _SemEmbedder:
    """Nenhum embedding novo: se o cache não tiver a pergunta, a varredura para."""

    def embed_query(self, text: str) -> list[float]:
        raise EmbeddingAusente(text)


def rodar_varredura(casos: Sequence[Caso], cab: dict[str, Any]) -> dict[str, Any]:
    itens = [
        {
            "id": c.id,
            "tipo": c.tipo,
            "deve_recusar": c.deve_recusar,
            "recusa_antecipada": c.recusa_antecipada,
            "top1": None if c.top1 is None else round(c.top1, 4),
            "similaridades": [round(t.similaridade, 4) for t in c.trechos],
        }
        for c in casos
    ]
    return {
        "cabecalho": cab,
        "grade": grade(casos),
        "distribuicao": distribuicao(casos),
        "tabela": tabela(casos),
        "itens": itens,
    }


def _celula_grade(
    titulo: str,
    dados: dict[tuple[float, int], dict[str, Any]],
    celula: Callable[[dict[str, Any]], str],
) -> str:
    linhas = [f"### {titulo}", "", "| limiar | " + " | ".join(f"k={k}" for k in KS) + " |"]
    linhas.append("|---|" + "---|" * len(KS))
    for lim in LIMIARES:
        valores = " | ".join(celula(dados[(lim, k)]) for k in KS)
        linhas.append(f"| {lim:.2f} | {valores} |")
    return "\n".join(linhas)


def _faixa(nome: str, r: dict[str, Any] | None) -> str:
    if r is None:
        return f"- {nome}: nenhum item"
    return (
        f"- {nome} (n={r['n']}): mín {r['min']:.4f}, mediana {r['mediana']:.4f}, máx {r['max']:.4f}"
    )


def markdown(rel: dict[str, Any]) -> str:
    cab = rel["cabecalho"]
    dados = {(e["limiar"], e["k"]): e for e in rel["grade"]}
    respondiveis = rel["grade"][0]["respondiveis"]
    d = rel["distribuicao"]
    partes = [
        "# Varredura de limiar e top-k",
        "",
        "| campo | valor |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in cab.items()),
        "",
        "Padrões atuais: limiar 0,68, top-k 8. Sem chamada ao DeepSeek nem embedding novo.",
        "Tokens estimados = caracteres dos k trechos / 4, sem o prompt de sistema.",
        "",
        "## Grade",
        "",
        _celula_grade(
            f"hit@k estrito (de {respondiveis} que devem responder)",
            dados,
            lambda e: f"{e['hit_estrito']}",
        ),
        "",
        _celula_grade(
            "hit@k por página",
            dados,
            lambda e: f"{e['hit_pagina']}",
        ),
        "",
        _celula_grade(
            "recusas indevidas (devem responder, top-1 abaixo do limiar)",
            dados,
            lambda e: str(len(e["recusas_indevidas"])),
        ),
        "",
        _celula_grade(
            "recusas corretas pelo limiar (devem recusar e chegam à busca)",
            dados,
            lambda e: str(len(e["recusas_corretas"])),
        ),
        "",
        _celula_grade(
            "tokens médios estimados por pergunta (zero se não chama o flash)",
            dados,
            lambda e: f"{e['tokens_medios_por_pergunta']:.0f}",
        ),
        "",
        "## Distribuição do top-1",
        "",
        _faixa("devem responder", d["devem_responder"]),
        _faixa("devem recusar e chegam à busca", d["devem_recusar_na_busca"]),
        "",
        "Recusas antecipadas (não chegam à busca): "
        + (", ".join(f"{i} ({m})" for i, m in d["recusas_antecipadas"].items()) or "nenhuma"),
        "",
        f"## Itens com origem fora do top-{K_ATUAL} ou top-1 abaixo de {LIMIAR_TOPO_BAIXO}",
        "",
        "| id | tipo | deve recusar | top-1 | similaridade da origem | posição da origem |",
        "|---|---|---|---|---|---|",
    ]
    for t in rel["tabela"]:
        sim = "—" if t["origem_similaridade"] is None else f"{t['origem_similaridade']:.4f}"
        partes.append(
            f"| {t['id']} | {t['tipo']} | {'sim' if t['deve_recusar'] else 'não'} | "
            f"{t['top1']:.4f} | {sim} | {t['origem_posicao']} |"
        )
    return "\n".join(partes) + "\n"


def main() -> int:
    settings = get_settings()
    engine = get_engine()
    garantir_banco_local(engine.url)
    itens = carregar_itens(None)
    modelo = f"{settings.gemini_embedding_model}@{settings.embedding_dimensions}"
    with Session(engine) as session:
        conhecimento = load_knowledge_base(session)
        companies = load_companies(session)
    cache = CacheEmbeddings(_SemEmbedder(), CACHE_EMBEDDINGS, modelo)

    def buscar(filtros: QueryFilters, vetor: list[float]) -> list[Hit]:
        with Session(engine) as session, session.begin():
            return search_chunks(
                session,
                query_vector=vetor,
                embedding_model=modelo,
                filters=filtros,
                k=K_MAXIMO,
            )

    try:
        casos = coletar(itens, conhecimento, companies, cache, buscar)
    except SemEmbedding as exc:
        print(f"parado: {exc}. Nenhum embedding novo foi gerado.", file=sys.stderr)
        return 1

    cab = {
        "tipo": "varredura",
        "data": dt.date.today().isoformat(),
        "commit": _commit(),
        "modelo_embedding": modelo,
        "conjunto_sha256": hashlib.sha256(CONJUNTO.read_bytes()).hexdigest(),
        "itens": len(casos),
        "chamadas_api": 0,
        "custo_usd": 0,
        "limiares": f"{LIMIARES[0]:.2f} a {LIMIARES[-1]:.2f}, passo 0,02",
        "ks": ", ".join(str(k) for k in KS),
    }
    rel = rodar_varredura(casos, cab)
    base = RESULTADOS / f"{cab['data']}-{cab['commit']}-varredura"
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
