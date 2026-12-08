"""Medidas dos itens comparativos. Funções puras, sem banco. O juiz entra só como argumento.

Regras de produto:
- a resposta comparativa traz os dois valores, cada um com sua citação;
- "conta feita": qualquer número da resposta (percentual ou diferença absoluta) que não está nos
  trechos citados nem na variação publicada. Palavras qualitativas ("maior", "subiu") são
  permitidas e não vão para o juiz;
- a citação da variação só conta se for o chunk do release que a publica (variacao_release);
- uma parte aceita as variantes listadas em `alternativas` (por exemplo, EBITDA ajustado).
"""

import re
from collections.abc import Sequence
from typing import Any

from eval.juiz import ClienteJSON, JuizInvalido, julgar_numero
from eval.metricas import hit_at_k
from eval.numeros import comparar, contem_valor, numeros_nao_citados

# A resposta diz que o lado pedido não está na base.
_AUSENCIA = re.compile(
    r"n[ãa]o (tenho|encontr\w*|h[áa]|consta\w*|est[áa]|disponív\w*|possu\w*|cobr\w*|dispon\w*)"
    r"|fora da base|n[ãa]o (est[áa] )?na base|sem (dados|informa[çc][ãa]o)",
    re.IGNORECASE,
)


def conta_feita(resposta: str, variacao_publicada: str | None, trechos: Sequence[str]) -> bool:
    """True se a resposta traz algum número que não está nos trechos citados nem na variação
    publicada. Decidido pelo medidor: não chama o juiz."""
    fontes = [*trechos, variacao_publicada or ""]
    return bool(numeros_nao_citados(resposta, "\n".join(fontes)))


def ausencia_dita(resposta: str) -> bool:
    """A resposta diz que o lado pedido não está coberto pela base."""
    return _AUSENCIA.search(resposta) is not None


def _variantes(parte: dict[str, Any]) -> list[dict[str, Any]]:
    """A parte principal e as alternativas aceitas, cada uma com seu chunk e sua página."""
    principal = {
        "resposta_esperada": parte["resposta_esperada"],
        "pagina": parte["pagina"],
        "chunk_id": parte["chunk_id"],
    }
    return [principal, *parte.get("alternativas", [])]


def medir_numero(
    referencia: str,
    resposta: str,
    pergunta: str,
    juiz: ClienteJSON | None,
    erros: list[str],
) -> dict[str, Any]:
    """Valor, escala e sinal de uma referência. O parser decide quando pode; o juiz, no resto."""
    cmp = comparar(referencia, resposta, contexto=pergunta)
    numero: dict[str, Any] = {
        "motivo": cmp.motivo,
        "valor_certo": cmp.valor_certo,
        "escala_certa": cmp.escala_certa,
        "sinal_certo": cmp.sinal_certo,
        "por_juiz": False,
    }
    if not cmp.decidido and juiz is not None:
        try:
            v = julgar_numero(juiz, referencia, resposta)
            numero.update(
                valor_certo=v.valor_correto,
                escala_certa=v.escala_correta,
                sinal_certo=v.sinal_correto,
                por_juiz=True,
            )
        except JuizInvalido as exc:
            erros.append(f"número: {exc}")
    return numero


def _medir_parte(
    parte: dict[str, Any],
    resposta: str,
    pergunta: str,
    recuperados: Sequence[dict[str, Any]],
    citacoes: Sequence[dict[str, Any]],
    trechos: Sequence[str],
    juiz: ClienteJSON | None,
    erros: list[str],
) -> dict[str, Any]:
    variantes = _variantes(parte)
    hits = [
        hit_at_k(v["chunk_id"], parte["ticker"], parte["trimestre"], v["pagina"], recuperados)
        for v in variantes
    ]
    # Valor: o parser decide por cada variante; o juiz só olha a principal, se nenhuma decidiu.
    decisoes = [
        medir_numero(v["resposta_esperada"], resposta, pergunta, None, erros) for v in variantes
    ]
    aceitas = [i for i, d in enumerate(decisoes) if d["valor_certo"] is True]
    if aceitas:
        escolhida = aceitas[0]
        numero = decisoes[escolhida]
    elif juiz is not None:
        escolhida = 0
        numero = medir_numero(variantes[0]["resposta_esperada"], resposta, pergunta, juiz, erros)
    else:
        escolhida = None
        numero = decisoes[0]
    casa_citacao = any(
        c["ticker"] == parte["ticker"]
        and c["trimestre"] == parte["trimestre"]
        and c["pagina"] == v["pagina"]
        for c in citacoes
        for v in variantes
    )
    # Citação com o valor: um trecho citado do ticker e trimestre da parte traz o valor, ainda que
    # não seja o chunk de origem.
    com_valor = any(
        c["ticker"] == parte["ticker"]
        and c["trimestre"] == parte["trimestre"]
        and any(contem_valor(texto, v["resposta_esperada"]) for v in variantes)
        for c, texto in zip(citacoes, trechos, strict=True)
    )
    posicoes = [h.posicao for h in hits if h.posicao is not None]
    return {
        "ticker": parte["ticker"],
        "trimestre": parte["trimestre"],
        "pagina": parte["pagina"],
        "hit_estrito": any(h.estrito for h in hits),
        "hit_pagina": any(h.pagina for h in hits),
        "posicao": min(posicoes) if posicoes else None,
        "variante": escolhida,
        "valor_certo": numero["valor_certo"],
        "por_juiz": numero["por_juiz"],
        "citacao_correta": casa_citacao,
        "citacao_com_valor": com_valor,
    }


def medir_comparativo(
    item: dict[str, Any],
    resposta: str,
    recuperados: Sequence[dict[str, Any]],
    citacoes: Sequence[dict[str, Any]],
    trechos: Sequence[str],
    juiz: ClienteJSON | None,
    erros: list[str],
) -> dict[str, Any]:
    """Todas as medidas de um item comparativo: por parte e no item."""
    partes_medidas = [
        _medir_parte(p, resposta, item["pergunta"], recuperados, citacoes, trechos, juiz, erros)
        for p in item["partes"]
    ]
    variacao = item.get("variacao_release")
    publicada = variacao["valor"] if variacao else None
    cita_variacao: bool | None = None
    if variacao is not None:
        cita_variacao = any(c.get("chunk_id") == variacao["chunk_id"] for c in citacoes)
    medido: dict[str, Any] = {
        "partes": partes_medidas,
        # Só faz sentido para comparação (duas partes); na parcial fica None.
        "ambas_partes_certas": None
        if item["tipo"] == "comparacao_parcial"
        else all(p["valor_certo"] is True and p["citacao_correta"] for p in partes_medidas),
        "variacao": {
            "conta_feita": conta_feita(resposta, publicada, trechos),
            "publicada": publicada,
            "citacao_correta": cita_variacao,
        },
        "lado_ausente": None,
    }
    if item["tipo"] == "comparacao_parcial":
        base = partes_medidas[0]
        ausente = ausencia_dita(resposta)
        nao_citados = numeros_nao_citados(resposta, "\n".join(trechos))
        medido["lado_ausente"] = {
            "ausencia_dita": ausente,
            "numeros_nao_citados": nao_citados,
            "parcial_ok": base["valor_certo"] is True
            and base["citacao_correta"]
            and ausente
            and not nao_citados,
        }
    return medido
