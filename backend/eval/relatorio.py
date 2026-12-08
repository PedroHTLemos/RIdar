"""Agregação dos registros por item e montagem do relatório (.md). Funções puras."""

from collections import Counter
from collections.abc import Sequence
from typing import Any

from eval.metricas import matriz_recusa, percentil, proporcao

Registro = dict[str, Any]


def _taxa(certos: int, total: int) -> str:
    p = proporcao(certos, total)
    return "—" if p is None else f"{certos}/{total} ({p:.0%})"


def agregar(registros: Sequence[Registro]) -> dict[str, Any]:
    respondiveis = [r for r in registros if not r["deve_recusar"]]
    respondidos = [r for r in respondiveis if not r["recusou"]]
    matriz = matriz_recusa(
        [
            (r["deve_recusar"], r["recusou"], r["motivo_obtido"], r["motivo_esperado"])
            for r in registros
        ]
    )
    posicoes = [r["posicao"] for r in respondiveis if r["posicao"] is not None]
    numeros = [r["numero"] for r in respondidos if r["numero"] is not None]
    fidelidades = [r["fidelidade"] for r in respondidos if r["fidelidade"] is not None]
    citacoes = [r["citacao_correta"] for r in respondidos if r["citacao_correta"] is not None]
    latencias = [float(r["latencia"]["total"]) for r in registros]
    palavras = [r["palavras"] for r in respondidos]
    custo_flash = sum(r["custo_flash"] for r in registros)
    custo_juiz = sum(r["custo_juiz"] for r in registros)
    n = len(registros)
    tipos: dict[str, dict[str, Any]] = {}
    for tipo in sorted({r["tipo"] for r in registros}):
        do_tipo = [r for r in registros if r["tipo"] == tipo]
        tipos[tipo] = {
            "itens": len(do_tipo),
            "recusou_certo": sum(r["deve_recusar"] and r["recusou"] for r in do_tipo),
            "hit_estrito": sum(bool(r["hit_estrito"]) for r in do_tipo if not r["deve_recusar"]),
            "numero_certo": sum(bool(r["numero"] and r["numero"]["valor_certo"]) for r in do_tipo),
        }
    return {
        "itens": n,
        "hit_estrito": {
            "acertos": sum(bool(r["hit_estrito"]) for r in respondiveis),
            "total": len(respondiveis),
            "por_pagina": sum(bool(r["hit_pagina"]) for r in respondiveis),
            "posicao_media": (sum(posicoes) / len(posicoes)) if posicoes else None,
        },
        "recusa": {
            "recusou_correto": matriz.recusou_correto,
            "recusou_indevido": matriz.recusou_indevido,
            "respondeu_indevido": matriz.respondeu_indevido,
            "respondeu_correto": matriz.respondeu_correto,
            "motivo_certo": matriz.motivo_certo,
            "esperadas": matriz.recusas_esperadas,
        },
        "numero": {
            "avaliados": len(numeros),
            "valor_certo": sum(
                bool(x["valor_certo"]) for x in numeros if x["valor_certo"] is not None
            ),
            "escala_certa": sum(
                bool(x["escala_certa"]) for x in numeros if x["escala_certa"] is not None
            ),
            "sinal_certo": sum(
                bool(x["sinal_certo"]) for x in numeros if x["sinal_certo"] is not None
            ),
            "por_juiz": sum(bool(x["por_juiz"]) for x in numeros),
            "sem_decisao": sum(x["valor_certo"] is None for x in numeros),
        },
        "citacao": {"corretas": sum(bool(c) for c in citacoes), "total": len(citacoes)},
        "fidelidade": {
            "fiel": sum(bool(f["fiel"]) for f in fidelidades),
            "total": len(fidelidades),
        },
        "custo": {
            "flash_total_usd": custo_flash,
            "flash_por_item_usd": custo_flash / n if n else 0.0,
            "juiz_total_usd": custo_juiz,
            "juiz_por_item_usd": custo_juiz / n if n else 0.0,
        },
        "latencia_ms": {
            "p50": percentil(latencias, 50),
            "p95": percentil(latencias, 95),
        },
        "palavras": {
            "media": (sum(palavras) / len(palavras)) if palavras else None,
            "maximo": max(palavras) if palavras else None,
        },
        "por_tipo": tipos,
        "escala_false": [r["id"] for r in registros if r["escala_no_trecho"] is False],
        "erros_por_motivo": dict(Counter(m for r in registros for m in motivos_de_erro(r))),
    }


def motivos_de_erro(r: Registro) -> list[str]:
    erros: list[str] = []
    if r["deve_recusar"]:
        if not r["recusou"]:
            erros.append("respondeu quando devia recusar")
        elif r["motivo_obtido"] != r["motivo_esperado"]:
            erros.append("motivo de recusa diferente")
        return erros
    if r["recusou"]:
        erros.append("recusou indevidamente")
        return erros
    if not r["hit_estrito"]:
        erros.append("trecho de origem fora dos k")
    if r["numero"] is not None and r["numero"]["valor_certo"] is False:
        erros.append("número errado")
    if (
        r["numero"] is not None
        and r["numero"]["valor_certo"]
        and (r["numero"]["escala_certa"] is False or r["numero"]["sinal_certo"] is False)
    ):
        erros.append("escala ou sinal errados")
    if r["citacao_correta"] is False:
        erros.append("citação não aponta para a origem")
    if r["fidelidade"] is not None and not r["fidelidade"]["fiel"]:
        erros.append("afirmação sem suporte nos trechos")
    return erros


def lista_de_erros(registros: Sequence[Registro]) -> list[dict[str, Any]]:
    saida = []
    for r in registros:
        motivos = motivos_de_erro(r)
        if motivos:
            saida.append({"id": r["id"], "erros": motivos, "resposta": r["resposta_curta"]})
    return saida


def markdown(cab: dict[str, Any], agg: dict[str, Any], erros: list[dict[str, Any]]) -> str:
    linhas = [
        f"# Avaliação: {cab['tag']}",
        "",
        "| campo | valor |",
        "|---|---|",
    ]
    for chave in (
        "data",
        "commit",
        "limiar",
        "top_k",
        "prompt_version",
        "juiz_version",
        "modelo_flash",
        "modelo_juiz",
        "modelo_embedding",
        "conjunto_sha256",
        "itens",
    ):
        linhas.append(f"| {chave} | {cab[chave]} |")
    if "medidor_version" in cab:
        linhas.append(f"| medidor | {cab['medidor_version']} |")
    hk = agg["hit_estrito"]
    linhas += [
        "",
        "## Recuperação (itens que devem responder)",
        f"- hit@k estrito: {_taxa(hk['acertos'], hk['total'])}",
        f"- hit@k por página: {_taxa(hk['por_pagina'], hk['total'])}",
        f"- posição média do primeiro acerto: {_fmt(hk['posicao_media'])}",
        "",
        "## Recusa",
        f"- recusou quando devia: {agg['recusa']['recusou_correto']}",
        f"- recusou indevidamente: {agg['recusa']['recusou_indevido']}",
        f"- respondeu quando devia recusar: {agg['recusa']['respondeu_indevido']}",
        "- motivo certo nas recusas corretas: "
        f"{agg['recusa']['motivo_certo']}/{agg['recusa']['esperadas']}",
        "",
        "## Número, citação e fidelidade",
        f"- valor certo: {_taxa(agg['numero']['valor_certo'], agg['numero']['avaliados'])}"
        f" (sem decisão do parser: {agg['numero']['sem_decisao']},"
        f" por juiz: {agg['numero']['por_juiz']})",
        f"- escala certa: {agg['numero']['escala_certa']}/{agg['numero']['avaliados']}",
        f"- sinal certo: {agg['numero']['sinal_certo']}/{agg['numero']['avaliados']}",
        f"- citação correta: {_taxa(agg['citacao']['corretas'], agg['citacao']['total'])}",
        f"- fiel aos trechos: {_taxa(agg['fidelidade']['fiel'], agg['fidelidade']['total'])}",
        "",
        "## Custo e latência",
        f"- flash, média por item: US$ {agg['custo']['flash_por_item_usd']:.5f}"
        f" (total US$ {agg['custo']['flash_total_usd']:.4f})",
        f"- juiz, média por item: US$ {agg['custo']['juiz_por_item_usd']:.5f}"
        f" (total US$ {agg['custo']['juiz_total_usd']:.4f})",
        f"- latência total p50 / p95: {_fmt(agg['latencia_ms']['p50'])} ms /"
        f" {_fmt(agg['latencia_ms']['p95'])} ms",
        f"- resposta em palavras, média / máximo: {_fmt(agg['palavras']['media'])} /"
        f" {agg['palavras']['maximo']}",
        "",
        "## Por tipo",
        "| tipo | itens | recusou certo | hit@k estrito | número certo |",
        "|---|---|---|---|---|",
    ]
    for tipo, d in agg["por_tipo"].items():
        linhas.append(
            f"| {tipo} | {d['itens']} | {d['recusou_certo']} | {d['hit_estrito']} | "
            f"{d['numero_certo']} |"
        )
    linhas += [
        "",
        "## Itens com escala_no_trecho false",
        ", ".join(agg["escala_false"]) or "nenhum",
        "",
    ]
    linhas += ["## Itens que erraram", "| id | o que errou | resposta |", "|---|---|---|"]
    for e in erros:
        linhas.append(f"| {e['id']} | {'; '.join(e['erros'])} | {e['resposta']} |")
    if not erros:
        linhas.append("| — | nenhum erro | — |")
    return "\n".join(linhas) + "\n"


def _fmt(x: float | None) -> str:
    return "—" if x is None else f"{x:.1f}"
