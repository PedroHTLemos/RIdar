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

from eval.gerar_conjunto import garantir_banco_local
from eval.juiz import (
    JUIZ_VERSION,
    JuizInvalido,
    julgar_citacao,
    julgar_fidelidade,
    julgar_numero,
)
from eval.metricas import hit_at_k
from eval.numeros import comparar
from eval.orcamento import ConfigEval, Orcamento, OrcamentoEsgotado, carregar_config, margem_usd
from eval.relatorio import agregar, lista_de_erros, markdown
from ridar.clients.deepseek import MAX_OUTPUT_TOKENS, DeepSeekClient, LLMReply
from ridar.clients.gemini import GeminiClient
from ridar.core.config import get_settings
from ridar.core.db import get_engine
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
        min_similarity=ctx.limiar,
        guard=None,
        log_to_db=False,
    )
    recusou = outcome.refused
    resposta = outcome.answer or ""
    recuperados = _recuperados(outcome)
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
    fidelidade: dict[str, Any] | None = None
    if respondeu:
        ref = item.get("resposta_esperada_pdf") or item["resposta_esperada"]
        cmp = comparar(ref, resposta, contexto=item["pergunta"])
        numero = {
            "motivo": cmp.motivo,
            "valor_certo": cmp.valor_certo,
            "escala_certa": cmp.escala_certa,
            "sinal_certo": cmp.sinal_certo,
            "por_juiz": False,
        }
        if not cmp.decidido and ctx.juiz is not None:
            try:
                v = julgar_numero(ctx.juiz, ref, resposta)
                numero.update(
                    valor_certo=v.valor_correto,
                    escala_certa=v.escala_correta,
                    sinal_certo=v.sinal_correto,
                    por_juiz=True,
                )
            except JuizInvalido as exc:
                erros_juiz.append(f"número: {exc}")

        conteudos = {c.n: outcome.hits[c.n - 1].content for c in outcome.citations}
        casou = any(
            c.ticker == item["ticker"]
            and c.quarter == item["trimestre"]
            and c.page == item["pagina"]
            for c in outcome.citations
        )
        citacao_correta = casou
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
        "fidelidade": fidelidade,
        "escala_no_trecho": item["escala_no_trecho"],
        "tokens": {
            "entrada": outcome.usage.input_tokens,
            "cache": outcome.usage.cache_hit_tokens,
            "saida": outcome.usage.output_tokens,
        },
        "custo_flash": ctx.flash.custo_total - custo_flash_0,
        "custo_juiz": (ctx.juiz.custo_total if ctx.juiz else 0.0) - custo_juiz_0,
        "latencia": latencia,
        "palavras": len(resposta.split()) if respondeu else 0,
        "erros_juiz": erros_juiz,
    }


MEDIDOR_VERSION = "medidor-v2-2026-12"


def _numero(
    item: dict[str, Any], resposta: str, pergunta: str, juiz: Medido | None, erros: list[str]
) -> dict[str, Any]:
    """Medição do número: o parser decide quando pode; o juiz só entra quando ele não decide."""
    ref = item.get("resposta_esperada_pdf") or item["resposta_esperada"]
    cmp = comparar(ref, resposta, contexto=pergunta)
    numero: dict[str, Any] = {
        "motivo": cmp.motivo,
        "valor_certo": cmp.valor_certo,
        "escala_certa": cmp.escala_certa,
        "sinal_certo": cmp.sinal_certo,
        "por_juiz": False,
    }
    if not cmp.decidido and juiz is not None:
        try:
            v = julgar_numero(juiz, ref, resposta)
            numero.update(
                valor_certo=v.valor_correto,
                escala_certa=v.escala_correta,
                sinal_certo=v.sinal_correto,
                por_juiz=True,
            )
        except JuizInvalido as exc:
            erros.append(f"número: {exc}")
    return numero


def reavaliar(
    caminho: Path,
    juiz: Medido | None,
    conjunto: Path = CONJUNTO,
) -> dict[str, Any]:
    """Recalcula o número de cada resposta salva, sem chamar o flash. Mantém o resto do registro
    (citações, fidelidade, custos e latências) e regrava o .json e o .md no mesmo caminho."""
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    cab = dados["cabecalho"]
    sha = hashlib.sha256(conjunto.read_bytes()).hexdigest()
    if sha != cab["conjunto_sha256"]:
        raise SystemExit("o conjunto mudou desde esta rodada: não dá para reavaliar")
    por_id = {i["id"]: i for i in yaml.safe_load(conjunto.read_text(encoding="utf-8"))["itens"]}
    gasto_0 = juiz.custo_total if juiz else 0.0
    for r in dados["itens"]:
        if r["deve_recusar"] or r["recusou"]:
            continue
        erros: list[str] = []
        r["numero"] = _numero(por_id[r["id"]], r["resposta"], r["pergunta"], juiz, erros)
        r["erros_juiz"] = r["erros_juiz"] + erros
    agg = agregar(dados["itens"])
    cab.update(
        medidor_version=MEDIDOR_VERSION,
        reavaliado_em=dt.date.today().isoformat(),
        gasto_da_reavaliacao_usd=round((juiz.custo_total if juiz else 0.0) - gasto_0, 6),
    )
    caminho.write_text(
        json.dumps(
            {"cabecalho": cab, "agregado": agg, "itens": dados["itens"]},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    caminho.with_suffix(".md").write_text(
        markdown(cab, agg, lista_de_erros(dados["itens"])), encoding="utf-8"
    )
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

    agg = agregar(registros)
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
        "itens": len(registros),
        "gasto_da_rodada_usd": round(orcamento.gasto_usd() - gasto_inicial, 6),
        "gasto_acumulado_usd": round(orcamento.gasto_usd(), 6),
    }
    base = RESULTADOS / f"{data}-{commit}-{args.tag}"
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    erros = lista_de_erros(registros)
    base.with_suffix(".json").write_text(
        json.dumps(
            {"cabecalho": cab, "agregado": agg, "itens": registros}, ensure_ascii=False, indent=2
        ),
        encoding="utf-8",
    )
    md = markdown(cab, agg, erros)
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
