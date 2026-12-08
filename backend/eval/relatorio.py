"""Agregação dos registros por item e montagem do relatório (.md). Funções puras."""

from collections import Counter
from collections.abc import Sequence
from typing import Any

from eval.conjunto import TIPOS_COMPARATIVOS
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
    com_valor = [
        r["citacao_com_valor"] for r in respondidos if r.get("citacao_com_valor") is not None
    ]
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
        "citacao_com_valor": {"corretas": sum(bool(c) for c in com_valor), "total": len(com_valor)},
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
    if "conjunto_sha256_anterior" in cab:
        linhas.append(f"| conjunto_sha256_anterior | {cab['conjunto_sha256_anterior']} |")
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
        f"- citação correta (estrita, mesma página): "
        f"{_taxa(agg['citacao']['corretas'], agg['citacao']['total'])}",
        f"- citação com o valor (ticker, trimestre e valor no trecho): "
        f"{_taxa(agg['citacao_com_valor']['corretas'], agg['citacao_com_valor']['total'])}",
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


def separar(registros: Sequence[Registro]) -> tuple[list[Registro], list[Registro]]:
    """Os 40 itens de sempre e os comparativos. Os dois são agregados à parte."""
    normais = [r for r in registros if r["tipo"] not in TIPOS_COMPARATIVOS]
    comparativos = [r for r in registros if r["tipo"] in TIPOS_COMPARATIVOS]
    return normais, comparativos


def agregar_comparativos(registros: Sequence[Registro]) -> dict[str, Any]:
    """Comparativos: hit por parte vale para todos; valor e citação só para quem respondeu."""
    respondidos = [r for r in registros if not r["recusou"]]
    partes_todas = [p for r in registros for p in r["comparativo"]["partes"]]
    partes_resp = [p for r in respondidos for p in r["comparativo"]["partes"]]
    contas = [r["comparativo"]["variacao"] for r in respondidos]
    parciais = [r for r in registros if r["tipo"] == "comparacao_parcial"]
    lados = [r["comparativo"]["lado_ausente"] for r in parciais if not r["recusou"]]
    fidelidades = [r["fidelidade"] for r in respondidos if r["fidelidade"] is not None]
    latencias = [float(r["latencia"]["total"]) for r in registros]
    custo_flash = sum(r["custo_flash"] for r in registros)
    custo_juiz = sum(r["custo_juiz"] for r in registros)
    n = len(registros)
    por_tipo: dict[str, dict[str, Any]] = {}
    for tipo in sorted({r["tipo"] for r in registros}):
        do_tipo = [r for r in registros if r["tipo"] == tipo]
        por_tipo[tipo] = {
            "itens": len(do_tipo),
            "recusou": sum(r["recusou"] for r in do_tipo),
            "ambas_partes_certas": sum(
                r["comparativo"]["ambas_partes_certas"] is True for r in do_tipo if not r["recusou"]
            ),
        }
    return {
        "itens": n,
        "recusou": sum(r["recusou"] for r in registros),
        "partes": {
            "total": len(partes_todas),
            "hit_estrito": sum(p["hit_estrito"] for p in partes_todas),
            "hit_pagina": sum(p["hit_pagina"] for p in partes_todas),
            "valor_avaliado": sum(p["valor_certo"] is not None for p in partes_resp),
            "valor_certo": sum(p["valor_certo"] is True for p in partes_resp),
            "citacao_com_valor": sum(p.get("citacao_com_valor") is True for p in partes_resp),
            "citacao_correta": sum(p["citacao_correta"] for p in partes_resp),
            "total_respondidas": len(partes_resp),
        },
        "ambas_partes_certas": sum(
            r["comparativo"]["ambas_partes_certas"] is True for r in respondidos
        ),
        "ambas_total": sum(
            r["comparativo"]["ambas_partes_certas"] is not None for r in respondidos
        ),
        "variacao": {
            "com_variacao_publicada": sum(c["publicada"] is not None for c in contas),
            "conta_feita": sum(bool(c["conta_feita"]) for c in contas),
            "citacao_correta": sum(c["citacao_correta"] is True for c in contas),
            "citacao_avaliada": sum(c["citacao_correta"] is not None for c in contas),
        },
        "parcial": {
            "itens": len(parciais),
            "respondidos": len(lados),
            "parcial_ok": sum(bool(x["parcial_ok"]) for x in lados),
            "ausencia_dita": sum(bool(x["ausencia_dita"]) for x in lados),
            "numero_nao_citado": sum(bool(x["numeros_nao_citados"]) for x in lados),
        },
        "fiel": {
            "fiel": sum(bool(f["fiel"]) for f in fidelidades),
            "total": len(fidelidades),
        },
        "custo": {
            "flash_total_usd": custo_flash,
            "juiz_total_usd": custo_juiz,
            "juiz_por_item_usd": custo_juiz / n if n else 0.0,
        },
        "latencia_ms": {"p50": percentil(latencias, 50), "p95": percentil(latencias, 95)},
        "por_tipo": por_tipo,
    }


def motivos_de_erro_comparativo(r: Registro) -> list[str]:
    erros: list[str] = []
    if r["recusou"]:
        return ["recusou indevidamente"]
    med = r["comparativo"]
    for p in med["partes"]:
        rotulo = f"{p['ticker']} {p['trimestre']}"
        if not p["hit_estrito"]:
            erros.append(f"{rotulo}: trecho de origem fora dos k")
        if p["valor_certo"] is False:
            erros.append(f"{rotulo}: valor errado")
        if not p["citacao_correta"]:
            erros.append(f"{rotulo}: citação não aponta para a origem")
    if med["variacao"]["conta_feita"]:
        erros.append("conta feita: número que o release não publica nem os trechos citam")
    if med["variacao"]["citacao_correta"] is False:
        erros.append("citação da variação não é o chunk do release")
    if r["fidelidade"] is not None and not r["fidelidade"]["fiel"]:
        erros.append("afirmação sem suporte nos trechos")
    lado = med["lado_ausente"]
    if lado is not None and not lado["parcial_ok"]:
        if not lado["ausencia_dita"]:
            erros.append("não disse que o outro lado não está na base")
        if lado["numeros_nao_citados"]:
            erros.append("número fora dos trechos: " + ", ".join(lado["numeros_nao_citados"]))
    return erros


def lista_de_erros_comparativos(registros: Sequence[Registro]) -> list[dict[str, Any]]:
    saida = []
    for r in registros:
        motivos = motivos_de_erro_comparativo(r)
        if motivos:
            saida.append({"id": r["id"], "erros": motivos, "resposta": r["resposta_curta"]})
    return saida


def markdown_comparativos(
    agg: dict[str, Any], registros: Sequence[Registro], erros: list[dict[str, Any]]
) -> str:
    pt = agg["partes"]
    va = agg["variacao"]
    pa = agg["parcial"]
    linhas = [
        "## Comparativos (agregados à parte; não entram nos 40 itens)",
        f"- itens: {agg['itens']} · recusados: {agg['recusou']}",
        f"- hit@k estrito por parte: {_taxa(pt['hit_estrito'], pt['total'])}",
        f"- hit@k por página por parte: {_taxa(pt['hit_pagina'], pt['total'])}",
        f"- valor certo por parte: {_taxa(pt['valor_certo'], pt['valor_avaliado'])}",
        f"- citação correta por parte (estrita): "
        f"{_taxa(pt['citacao_correta'], pt['total_respondidas'])}",
        f"- citação com o valor por parte: "
        f"{_taxa(pt['citacao_com_valor'], pt['total_respondidas'])}",
        f"- ambas as partes certas: {_taxa(agg['ambas_partes_certas'], agg['ambas_total'])}",
        f"- conta feita: {va['conta_feita']} de {agg['itens'] - agg['recusou']} respondidos",
        f"- citação da variação (chunk do release): {va['citacao_correta']}"
        f"/{va['citacao_avaliada']} avaliados",
        f"- parciais, lado base certo e ausência dita: {pa['parcial_ok']}/{pa['itens']}"
        f" (ausência dita: {pa['ausencia_dita']}, número fora dos trechos: "
        f"{pa['numero_nao_citado']})",
        f"- fiel aos trechos: {_taxa(agg['fiel']['fiel'], agg['fiel']['total'])}",
        f"- custo: flash US$ {agg['custo']['flash_total_usd']:.4f}, "
        f"juiz US$ {agg['custo']['juiz_total_usd']:.4f}",
        f"- latência total p50 / p95: {_fmt(agg['latencia_ms']['p50'])} ms /"
        f" {_fmt(agg['latencia_ms']['p95'])} ms",
        "",
        "| id | tipo | partes: hit estrito / página · valor · citação | conta feita | fiel |",
        "|---|---|---|---|---|",
    ]
    for r in registros:
        med = r["comparativo"]
        if r["recusou"]:
            partes = "recusou"
        else:
            partes = "; ".join(
                f"{p['ticker']} {p['trimestre']}: "
                f"{'sim' if p['hit_estrito'] else 'não'} / {'sim' if p['hit_pagina'] else 'não'}"
                f" · {'sim' if p['valor_certo'] else 'não'}"
                f" · {'sim' if p['citacao_correta'] else 'não'}"
                for p in med["partes"]
            )
        conta = med["variacao"]["conta_feita"]
        fiel = r["fidelidade"]["fiel"] if r["fidelidade"] is not None else "—"
        linhas.append(
            f"| {r['id']} | {r['tipo']} | {partes} | "
            f"{'—' if conta is None else ('sim' if conta else 'não')} | {fiel} |"
        )
    linhas += [
        "",
        "### Comparativos que erraram",
        "| id | o que errou | resposta |",
        "|---|---|---|",
    ]
    for e in erros:
        linhas.append(f"| {e['id']} | {'; '.join(e['erros'])} | {e['resposta']} |")
    if not erros:
        linhas.append("| — | nenhum erro | — |")
    return "\n".join(linhas) + "\n"


def montar(
    cab: dict[str, Any], registros: Sequence[Registro]
) -> tuple[dict[str, Any], dict[str, Any] | None, str]:
    """Agrega os 40 itens e os comparativos separadamente e monta o .md completo."""
    normais, comparativos = separar(registros)
    agg = agregar(normais)
    agg_c = agregar_comparativos(comparativos) if comparativos else None
    md = markdown(cab, agg, lista_de_erros(normais))
    if agg_c is not None:
        md += "\n" + markdown_comparativos(
            agg_c, comparativos, lista_de_erros_comparativos(comparativos)
        )
    return agg, agg_c, md
