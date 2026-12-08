"""Roda os itens revisados do conjunto pelo pipeline do /ask e grava o relatório.

Uso: uv run python -m eval.rodar --tag v1-base [--itens nd01,rt01] [--sem-juiz]
                                 [--limiar 0.68] [--top-k 8]

O /ask roda com log_to_db=False: nada vai para ask_logs. O gasto do flash e do juiz vai para
backend/eval/.gastos.json (EVAL_BUDGET_USD). Os embeddings das perguntas ficam em
backend/eval/.cache/embeddings.json, para não gastar cota do Gemini de novo.
"""

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from eval.comparativos import medir_comparativo, medir_numero
from eval.conjunto import TIPOS_COMPARATIVOS, sha_dos_40
from eval.gerar_conjunto import garantir_banco_local
from eval.juiz import (
    JUIZ_VERSION,
    JuizInvalido,
    julgar_citacao,
    julgar_fidelidade,
)
from eval.metricas import hit_at_k
from eval.numeros import contem_valor
from eval.orcamento import ConfigEval, Orcamento, OrcamentoEsgotado, carregar_config, margem_usd
from eval.relatorio import montar
from ridar.clients.deepseek import MAX_OUTPUT_TOKENS, DeepSeekClient, LLMReply
from ridar.clients.gemini import GeminiClient
from ridar.core.config import get_settings
from ridar.core.db import get_engine
from ridar.db.models import Chunk
from ridar.rag.budget import Prices, cost_usd, worst_case_usd
from ridar.rag.prompt import PROMPT_VERSION
from ridar.rag.query import Quarter
from ridar.rag.service import AskOutcome, QueryEmbedder, ask

EVAL_DIR = Path(__file__).resolve().parent
CONJUNTO = EVAL_DIR / "conjunto.yaml"
RESULTADOS = EVAL_DIR / "results"
CACHE_EMBEDDINGS = EVAL_DIR / ".cache" / "embeddings.json"


class CacheEmbeddings:
    """Embedding de pergunta com cache em disco. A chave é modelo + pergunta (a dimensão está
    no nome do modelo, como na rota /ask)."""

    def __init__(self, embedder: QueryEmbedder, arquivo: Path, modelo: str) -> None:
        self._embedder = embedder
        self._arquivo = arquivo
        self._modelo = modelo
        self._dados: dict[str, list[float]] = (
            json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
        )
        self.chamadas = 0

    def _chave(self, texto: str) -> str:
        return hashlib.sha256(f"{self._modelo}|{texto}".encode()).hexdigest()

    def embed_query(self, text: str) -> list[float]:
        chave = self._chave(text)
        if chave not in self._dados:
            self._dados[chave] = self._embedder.embed_query(text)
            self.chamadas += 1
            self._arquivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._arquivo.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._dados), encoding="utf-8")
            os.replace(tmp, self._arquivo)
        return self._dados[chave]


@dataclass
class Medido:
    """Cliente DeepSeek com orçamento: confere antes de cada chamada e grava o custo depois."""

    cliente: DeepSeekClient
    orcamento: Orcamento
    model: str
    precos: Prices
    margem: float
    custo_total: float = 0.0

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        self.orcamento.verificar(self.margem)
        reply = self.cliente.complete_json(messages)
        custo = cost_usd(
            self.precos, reply.input_tokens, reply.cache_hit_tokens, reply.output_tokens
        )
        self.orcamento.registrar(
            self.model, reply.input_tokens, reply.cache_hit_tokens, reply.output_tokens, custo
        )
        self.custo_total += custo
        return reply


@dataclass
class Contexto:
    engine: Any
    embedder: CacheEmbeddings
    flash: Medido
    juiz: Medido | None
    embedding_model: str
    top_k: int
    top_k_lado: int
    limiar: float


def carregar_itens(ids: str | None) -> list[dict[str, Any]]:
    itens = yaml.safe_load(CONJUNTO.read_text(encoding="utf-8"))["itens"]
    revisados = [i for i in itens if i["revisado"] is True]
    if ids:
        pedidos = [x.strip() for x in ids.split(",") if x.strip()]
        desconhecidos = set(pedidos) - {i["id"] for i in revisados}
        if desconhecidos:
            raise SystemExit(f"ids não revisados ou inexistentes: {sorted(desconhecidos)}")
        revisados = [i for i in revisados if i["id"] in pedidos]
    return revisados


def _recuperados(outcome: AskOutcome) -> list[dict[str, Any]]:
    return [
        {
            "chunk_id": h.chunk_id,
            "ticker": h.ticker,
            "trimestre": Quarter(h.fiscal_year, h.fiscal_quarter).label,
            "pagina": h.page,
            "similaridade": round(h.similarity, 4),
        }
        for h in outcome.hits
    ]


def executar_item(item: dict[str, Any], ctx: Contexto) -> dict[str, Any]:
    custo_flash_0 = ctx.flash.custo_total
    custo_juiz_0 = ctx.juiz.custo_total if ctx.juiz else 0.0
    outcome = ask(
        item["pergunta"],
        ticker=None,
        quarter=None,
        engine=ctx.engine,
        embedder=ctx.embedder,
        llm=ctx.flash,
        embedding_model=ctx.embedding_model,
        top_k=ctx.top_k,
        top_k_lado=ctx.top_k_lado,
        min_similarity=ctx.limiar,
        guard=None,
        log_to_db=False,
    )
    recusou = outcome.refused
    resposta = outcome.answer or ""
    recuperados = _recuperados(outcome)
    if item["tipo"] in TIPOS_COMPARATIVOS:
        return _registro_comparativo(item, ctx, outcome, custo_flash_0, custo_juiz_0)
    acerto = hit_at_k(
        item.get("chunk_id"), item["ticker"], item["trimestre"], item["pagina"], recuperados
    )
    citacoes = [
        {"n": c.n, "ticker": c.ticker, "trimestre": c.quarter, "pagina": c.page}
        for c in outcome.citations
    ]
    erros_juiz: list[str] = []
    respondeu = not item["deve_recusar"] and not recusou

    numero: dict[str, Any] | None = None
    citacao_correta: bool | None = None
    citacao_com_valor: bool | None = None
    fidelidade: dict[str, Any] | None = None
    if respondeu:
        numero = _numero(item, resposta, item["pergunta"], ctx.juiz, erros_juiz)

        conteudos = {c.n: outcome.hits[c.n - 1].content for c in outcome.citations}
        casou = any(
            c.ticker == item["ticker"]
            and c.quarter == item["trimestre"]
            and c.page == item["pagina"]
            for c in outcome.citations
        )
        citacao_correta = casou
        citacao_com_valor = _citacao_com_valor(
            item, outcome.citations, {c.n: conteudos[c.n] for c in outcome.citations}
        )
        if not casou and ctx.juiz is not None and outcome.citations:
            citacao_correta = False
            for c in outcome.citations:
                try:
                    if julgar_citacao(ctx.juiz, resposta, conteudos[c.n]):
                        citacao_correta = True
                        break
                except JuizInvalido as exc:
                    erros_juiz.append(f"citação: {exc}")

        if ctx.juiz is not None:
            try:
                f = julgar_fidelidade(
                    ctx.juiz,
                    item["pergunta"],
                    resposta,
                    [conteudos[c.n] for c in outcome.citations],
                )
                fidelidade = {"fiel": f.fiel, "sem_suporte": f.sem_suporte}
            except JuizInvalido as exc:
                erros_juiz.append(f"fidelidade: {exc}")

    latencia = outcome.latency.as_dict()
    return {
        "id": item["id"],
        "tipo": item["tipo"],
        "pergunta": item["pergunta"],
        "deve_recusar": item["deve_recusar"],
        "motivo_esperado": item["motivo_recusa_esperado"],
        "recusou": recusou,
        "motivo_obtido": outcome.refusal_reason,
        "resposta": resposta,
        "resposta_curta": resposta[:160],
        "citacoes": citacoes,
        "recuperados": recuperados,
        "hit_estrito": acerto.estrito,
        "hit_pagina": acerto.pagina,
        "posicao": acerto.posicao,
        "numero": numero,
        "citacao_correta": citacao_correta,
        "citacao_com_valor": citacao_com_valor,
        "fidelidade": fidelidade,
        "escala_no_trecho": item["escala_no_trecho"],
        "tokens": {
            "entrada": outcome.usage.input_tokens,
            "cache": outcome.usage.cache_hit_tokens,
            "saida": outcome.usage.output_tokens,
            "estimada_entrada": outcome.tokens_estimados,
        },
        "custo_flash": ctx.flash.custo_total - custo_flash_0,
        "custo_juiz": (ctx.juiz.custo_total if ctx.juiz else 0.0) - custo_juiz_0,
        "latencia": latencia,
        "palavras": len(resposta.split()) if respondeu else 0,
        "erros_juiz": erros_juiz,
    }


MEDIDOR_VERSION = "medidor-v4-2026-12"

# sha256 do conjunto de 40 itens, antes dos comparativos (ETAPA 9d). Todo resultado grava esse
# valor como referência: os 40 itens não mudaram, só o arquivo cresceu.
CONJUNTO_SHA_ANTERIOR = "7b733047df4ceba9607a45b3a2d28a7f6f1704ae19cb0e17ed9b77a3a775b18e"
# sha256 canônico dos 40 itens originais (sha_dos_40). Não muda quando se acrescentam comparativos.
CONJUNTO_40_SHA = "63bf77e499e6783481a658d8345c17f3ccaf0d4fabbf270b0faad2bebed92b28"


def conjunto_compativel(cab: dict[str, Any], itens: list[dict[str, Any]]) -> bool:
    """A reavaliação só vale se os 40 itens originais são os mesmos da rodada. O arquivo pode
    ter crescido com comparativos."""
    return bool(sha_dos_40(itens) == cab.get("conjunto_40_sha256", CONJUNTO_40_SHA))


def _numero(
    item: dict[str, Any], resposta: str, pergunta: str, juiz: Medido | None, erros: list[str]
) -> dict[str, Any]:
    """Medição do número: o parser decide quando pode; o juiz só entra quando ele não decide."""
    ref = item.get("resposta_esperada_pdf") or item["resposta_esperada"]
    return medir_numero(ref, resposta, pergunta, juiz, erros)


def _registro_comparativo(
    item: dict[str, Any],
    ctx: Contexto,
    outcome: AskOutcome,
    custo_flash_0: float,
    custo_juiz_0: float,
) -> dict[str, Any]:
    """Registro de um item comparativo. Sem resposta (recusa), as medidas de valor e citação
    ficam sem decisão, e a parte de recuperação continua valendo."""
    recusou = outcome.refused
    resposta = "" if recusou else (outcome.answer or "")
    recuperados = _recuperados(outcome)
    citacoes = [
        {
            "n": c.n,
            "ticker": c.ticker,
            "trimestre": c.quarter,
            "pagina": c.page,
            "chunk_id": outcome.hits[c.n - 1].chunk_id,
        }
        for c in outcome.citations
    ]
    trechos = [outcome.hits[c.n - 1].content for c in outcome.citations]
    erros_juiz: list[str] = []
    juiz = None if recusou else ctx.juiz
    medido = medir_comparativo(item, resposta, recuperados, citacoes, trechos, juiz, erros_juiz)
    fidelidade: dict[str, Any] | None = None
    if juiz is not None and trechos:
        try:
            f = julgar_fidelidade(juiz, item["pergunta"], resposta, trechos)
            fidelidade = {"fiel": f.fiel, "sem_suporte": f.sem_suporte}
        except JuizInvalido as exc:
            erros_juiz.append(f"fidelidade: {exc}")
    return {
        "id": item["id"],
        "tipo": item["tipo"],
        "pergunta": item["pergunta"],
        "deve_recusar": False,
        "recusou": recusou,
        "motivo_obtido": outcome.refusal_reason,
        "resposta": resposta,
        "resposta_curta": resposta[:160],
        "citacoes": citacoes,
        "recuperados": recuperados,
        "trechos_citados": trechos,
        "comparativo": medido,
        "fidelidade": fidelidade,
        "tokens": {
            "entrada": outcome.usage.input_tokens,
            "cache": outcome.usage.cache_hit_tokens,
            "saida": outcome.usage.output_tokens,
            "estimada_entrada": outcome.tokens_estimados,
        },
        "custo_flash": ctx.flash.custo_total - custo_flash_0,
        "custo_juiz": (ctx.juiz.custo_total if ctx.juiz else 0.0) - custo_juiz_0,
        "latencia": outcome.latency.as_dict(),
        "palavras": len(resposta.split()),
        "erros_juiz": erros_juiz,
    }


@dataclass(frozen=True)
class _Cit:
    """Citação como fica no registro salvo (campos de _recuperados e citacoes)."""

    n: int
    ticker: str
    quarter: str


def _citacao_com_valor(
    item: dict[str, Any],
    citacoes: Sequence[Any],
    textos: dict[int, str],
) -> bool:
    """Citação com o valor: algum trecho citado do ticker e trimestre do item traz o valor
    esperado. Diferente da citação estrita: não exige a mesma página nem o chunk de origem."""
    ref = item.get("resposta_esperada_pdf") or item["resposta_esperada"]
    if not ref:
        return False
    return any(
        c.ticker == item["ticker"]
        and c.quarter == item["trimestre"]
        and contem_valor(textos.get(c.n, ""), ref)
        for c in citacoes
    )


def _textos_dos_chunks(ids: list[int]) -> dict[int, str]:
    """Texto dos chunks do banco local, para reavaliar resultados que não guardaram o texto."""
    if not ids:
        return {}
    with Session(get_engine()) as session:
        rows = session.execute(select(Chunk.id, Chunk.content).where(Chunk.id.in_(ids))).all()
    return {int(i): str(c) for i, c in rows}


def reavaliar(
    caminho: Path,
    juiz: Medido | None,
    conjunto: Path = CONJUNTO,
) -> dict[str, Any]:
    """Recalcula o número de cada resposta salva, sem chamar o flash. Mantém o resto do registro
    (citações, fidelidade, custos e latências) e regrava o .json e o .md no mesmo caminho."""
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    cab = dados["cabecalho"]
    todos = yaml.safe_load(conjunto.read_text(encoding="utf-8"))["itens"]
    if not conjunto_compativel(cab, todos):
        raise SystemExit("os 40 itens originais mudaram desde esta rodada: não dá para reavaliar")
    por_id = {i["id"]: i for i in todos}
    gasto_0 = juiz.custo_total if juiz else 0.0
    for r in dados["itens"]:
        if r["deve_recusar"] or r["recusou"]:
            continue
        erros: list[str] = []
        ids = [rec["chunk_id"] for rec in r.get("recuperados", [])]
        por_chunk = _textos_dos_chunks(ids)
        # Citação n aponta para recuperados[n-1]: a busca e a numeração são as mesmas.
        textos_por_n = {
            c["n"]: por_chunk.get(r["recuperados"][c["n"] - 1]["chunk_id"], "")
            for c in r["citacoes"]
        }
        if r["tipo"] not in TIPOS_COMPARATIVOS:
            r["citacao_com_valor"] = _citacao_com_valor(
                por_id[r["id"]],
                [_Cit(c["n"], c["ticker"], c["trimestre"]) for c in r["citacoes"]],
                textos_por_n,
            )
        if r["tipo"] in TIPOS_COMPARATIVOS:
            r["comparativo"] = medir_comparativo(
                por_id[r["id"]],
                r["resposta"],
                r["recuperados"],
                r["citacoes"],
                r["trechos_citados"],
                juiz,
                erros,
            )
        else:
            r["numero"] = _numero(por_id[r["id"]], r["resposta"], r["pergunta"], juiz, erros)
        r["erros_juiz"] = r["erros_juiz"] + erros
    cab.update(
        medidor_version=MEDIDOR_VERSION,
        reavaliado_em=dt.date.today().isoformat(),
        gasto_da_reavaliacao_usd=round((juiz.custo_total if juiz else 0.0) - gasto_0, 6),
    )
    agg, agg_c, md = montar(cab, dados["itens"])
    caminho.write_text(
        json.dumps(
            {
                "cabecalho": cab,
                "agregado": agg,
                "agregado_comparativos": agg_c,
                "itens": dados["itens"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    caminho.with_suffix(".md").write_text(md, encoding="utf-8")
    return dict(cab)


def _commit() -> str:
    out = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=EVAL_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout.strip()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Roda o conjunto de avaliação.")
    parser.add_argument("--tag", default=None)
    parser.add_argument(
        "--reavaliar", type=Path, default=None, help="results .json a recalcular (sem flash)"
    )
    parser.add_argument("--itens", default=None, help="ids separados por vírgula")
    parser.add_argument("--sem-juiz", action="store_true")
    parser.add_argument("--limiar", type=float, default=None)
    parser.add_argument("--top-k", type=int, default=None)
    args = parser.parse_args(argv)

    settings = get_settings()
    config: ConfigEval = carregar_config(settings)
    if args.reavaliar is not None:
        if settings.deepseek_api_key is None and not args.sem_juiz:
            print("DEEPSEEK_API_KEY é necessária para o juiz.", file=sys.stderr)
            return 1
        orc = Orcamento(config.teto_usd)
        juiz_r = None
        if not args.sem_juiz:
            juiz_r = Medido(
                cliente=DeepSeekClient(
                    settings.deepseek_api_key.get_secret_value(),  # type: ignore[union-attr]
                    settings.deepseek_base_url,
                    config.modelo,
                ),
                orcamento=orc,
                model=config.modelo,
                precos=config.precos,
                margem=margem_usd(config),
            )
        try:
            cab = reavaliar(args.reavaliar, juiz_r)
        except OrcamentoEsgotado as exc:
            print(f"parado no teto de orçamento: {exc}", file=sys.stderr)
            return 2
        print(f"reavaliado: {args.reavaliar} (medidor {cab['medidor_version']})")
        print(f"gasto da reavaliação: US$ {cab['gasto_da_reavaliacao_usd']:.4f}")
        return 0
    if args.tag is None:
        parser.error("--tag é obrigatório sem --reavaliar")
    if settings.gemini_api_key is None or settings.deepseek_api_key is None:
        print("GEMINI_API_KEY e DEEPSEEK_API_KEY são necessárias.", file=sys.stderr)
        return 1
    engine = get_engine()
    garantir_banco_local(engine.url)

    itens = carregar_itens(args.itens)
    limiar = args.limiar if args.limiar is not None else settings.rag_min_similarity
    top_k = args.top_k if args.top_k is not None else settings.rag_top_k
    dims = settings.embedding_dimensions
    modelo_embedding = f"{settings.gemini_embedding_model}@{dims}"

    orcamento = Orcamento(config.teto_usd)
    precos_flash = Prices(
        input_per_m=settings.deepseek_price_input_per_m,
        cached_per_m=settings.deepseek_price_input_cached_per_m,
        output_per_m=settings.deepseek_price_output_per_m,
    )
    api_key = settings.deepseek_api_key.get_secret_value()
    flash = Medido(
        cliente=DeepSeekClient(api_key, settings.deepseek_base_url, settings.deepseek_model),
        orcamento=orcamento,
        model=settings.deepseek_model,
        precos=precos_flash,
        margem=worst_case_usd(
            precos_flash, settings.deepseek_max_context_tokens, MAX_OUTPUT_TOKENS, 1
        ),
    )
    juiz = None
    if not args.sem_juiz:
        juiz = Medido(
            cliente=DeepSeekClient(api_key, settings.deepseek_base_url, config.modelo),
            orcamento=orcamento,
            model=config.modelo,
            precos=config.precos,
            margem=margem_usd(config),
        )
    gemini = GeminiClient(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.gemini_embedding_model,
        dimensions=dims,
    )
    ctx = Contexto(
        engine=engine,
        embedder=CacheEmbeddings(gemini, CACHE_EMBEDDINGS, modelo_embedding),
        flash=flash,
        juiz=juiz,
        embedding_model=modelo_embedding,
        top_k=top_k,
        top_k_lado=settings.rag_top_k_lado,
        limiar=limiar,
    )

    registros: list[dict[str, Any]] = []
    gasto_inicial = orcamento.gasto_usd()
    try:
        for item in itens:
            registros.append(executar_item(item, ctx))
            print(f"  {item['id']} ok", file=sys.stderr)
    except OrcamentoEsgotado as exc:
        print(f"parado no teto de orçamento: {exc}", file=sys.stderr)
        return 2

    data = dt.date.today().isoformat()
    commit = _commit()
    cab = {
        "tag": args.tag,
        "data": data,
        "commit": commit,
        "limiar": limiar,
        "top_k": top_k,
        "prompt_version": PROMPT_VERSION,
        "juiz_version": JUIZ_VERSION,
        "modelo_flash": settings.deepseek_model,
        "modelo_juiz": "sem juiz" if args.sem_juiz else config.modelo,
        "modelo_embedding": modelo_embedding,
        "conjunto_sha256": hashlib.sha256(CONJUNTO.read_bytes()).hexdigest(),
        "conjunto_sha256_anterior": CONJUNTO_SHA_ANTERIOR,
        "conjunto_40_sha256": CONJUNTO_40_SHA,
        "medidor_version": MEDIDOR_VERSION,
        "itens": len(registros),
        "gasto_da_rodada_usd": round(orcamento.gasto_usd() - gasto_inicial, 6),
        "gasto_acumulado_usd": round(orcamento.gasto_usd(), 6),
    }
    base = RESULTADOS / f"{data}-{commit}-{args.tag}"
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    agg, agg_c, md = montar(cab, registros)
    base.with_suffix(".json").write_text(
        json.dumps(
            {"cabecalho": cab, "agregado": agg, "agregado_comparativos": agg_c, "itens": registros},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    base.with_suffix(".md").write_text(md, encoding="utf-8")
    print(md)
    print(f"arquivos: {base.with_suffix('.md')} e {base.with_suffix('.json')}")
    print(
        f"gasto da rodada: US$ {cab['gasto_da_rodada_usd']:.4f} · acumulado da avaliação: "
        f"US$ {cab['gasto_acumulado_usd']:.4f} de US$ {config.teto_usd:.2f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
