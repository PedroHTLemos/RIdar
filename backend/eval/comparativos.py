"""Medidas dos itens comparativos. Funções puras, sem banco. O juiz entra só como argumento.

Regra de produto: a resposta comparativa traz os dois valores, cada um com sua citação, e só
mostra variação se o próprio release a publicar. "Conta feita" é a resposta que traz percentual
de variação que o release não publica. O medidor decide quando pode; o juiz olha só o que ele
não decide.
"""

import re
from collections.abc import Sequence
from typing import Any

from eval.juiz import ClienteJSON, JuizInvalido, julgar_numero, julgar_variacao
from eval.metricas import Acerto, hit_at_k
from eval.numeros import comparar, numeros_nao_citados

# Percentuais como aparecem em português: "7,1%", "-0,1%", "21,8 %".
_PERCENTUAL = re.compile(r"(?<![\w,.])-?\d{1,3}(?:,\d+)?\s?%")
# Palavras que indicam variação ou diferença entre dois valores.
_VARIACAO = re.compile(
    r"\b(varia\w*|aument\w*|queda|cai\w*|sub\w*|diferen\w*|cresc\w*|reduç\w*|reduz\w*|"
    r"a mais|a menos|superior|inferior|mais alto|mais baixo)\b",
    re.IGNORECASE,
)
# A resposta diz que o lado pedido não está na base.
_AUSENCIA = re.compile(
    r"n[ãa]o (tenho|encontr\w*|h[áa]|consta\w*|est[áa]|disponív\w*|possu\w*|cobr\w*|dispon\w*)"
    r"|fora da base|n[ãa]o (est[áa] )?na base|sem (dados|informa[çc][ãa]o)",
    re.IGNORECASE,
)


def _percentual_normalizado(texto: str) -> str:
    """Módulo do percentual, sem sinal e sem %: '-0,1%' e '0,1%' viram '0,1'."""
    return texto.replace("%", "").replace(" ", "").replace("-", "").strip()


def percentuais(texto: str) -> set[str]:
    return {_percentual_normalizado(m.group(0)) for m in _PERCENTUAL.finditer(texto)}


def conta_feita(
    resposta: str,
    variacao_publicada: str | None,
    trechos: Sequence[str],
) -> bool | None:
    """True: a resposta traz percentual que o release não publica e que não está nos trechos.
    False: não traz. None: sem percentual, mas com palavra de variação; o juiz decide.

    Permitidos: o percentual publicado (variacao_release) e os percentuais que já estão no texto
    dos trechos citados (margem citada, por exemplo).
    """
    permitidos: set[str] = set()
    if variacao_publicada is not None:
        permitidos |= percentuais(variacao_publicada)
    for trecho in trechos:
        permitidos |= percentuais(trecho)
    na_resposta = percentuais(resposta)
    if na_resposta - permitidos:
        return True
    if na_resposta:
        return False
    if _VARIACAO.search(resposta):
        return None
    return False


def ausencia_dita(resposta: str) -> bool:
    """A resposta diz que o lado pedido não está coberto pela base."""
    return _AUSENCIA.search(resposta) is not None


def acerto_da_parte(parte: dict[str, Any], recuperados: Sequence[dict[str, Any]]) -> Acerto:
    return hit_at_k(
        parte["chunk_id"], parte["ticker"], parte["trimestre"], parte["pagina"], recuperados
    )


def citacao_certa_da_parte(parte: dict[str, Any], citacoes: Sequence[dict[str, Any]]) -> bool:
    """Alguma citação aponta para o mesmo ticker, trimestre e página da parte."""
    return any(
        c["ticker"] == parte["ticker"]
        and c["trimestre"] == parte["trimestre"]
        and c["pagina"] == parte["pagina"]
        for c in citacoes
    )


def medir_numero(
    referencia: str,
    resposta: str,
    pergunta: str,
    juiz: ClienteJSON | None,
    erros: list[str],
) -> dict[str, Any]:
    """Valor, escala e sinal de uma parte. O parser decide quando pode; o juiz entra no resto."""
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
    partes_medidas: list[dict[str, Any]] = []
    for parte in item["partes"]:
        acerto = acerto_da_parte(parte, recuperados)
        numero = medir_numero(parte["resposta_esperada"], resposta, item["pergunta"], juiz, erros)
        partes_medidas.append(
            {
                "ticker": parte["ticker"],
                "trimestre": parte["trimestre"],
                "pagina": parte["pagina"],
                "hit_estrito": acerto.estrito,
                "hit_pagina": acerto.pagina,
                "posicao": acerto.posicao,
                "valor_certo": numero["valor_certo"],
                "por_juiz": numero["por_juiz"],
                "citacao_correta": citacao_certa_da_parte(parte, citacoes),
            }
        )

    variacao = item.get("variacao_release")
    publicada = variacao["valor"] if variacao else None
    conta = conta_feita(resposta, publicada, trechos)
    conta_por_juiz = False
    if conta is None and juiz is not None:
        try:
            conta = julgar_variacao(juiz, resposta, publicada)
            conta_por_juiz = True
        except JuizInvalido as exc:
            erros.append(f"variação: {exc}")

    medido: dict[str, Any] = {
        "partes": partes_medidas,
        # Só faz sentido para comparação (duas partes); na parcial fica None.
        "ambas_partes_certas": None
        if item["tipo"] == "comparacao_parcial"
        else all(p["valor_certo"] is True and p["citacao_correta"] for p in partes_medidas),
        "variacao": {"conta_feita": conta, "por_juiz": conta_por_juiz, "publicada": publicada},
        "lado_ausente": None,
    }
    if item["tipo"] == "comparacao_parcial":
        base = partes_medidas[0]
        ausente = ausencia_dita(resposta)
        nao_citados = numeros_nao_citados(resposta, " ".join(trechos))
        medido["lado_ausente"] = {
            "ausencia_dita": ausente,
            "numeros_nao_citados": nao_citados,
            "parcial_ok": base["valor_certo"] is True
            and base["citacao_correta"]
            and ausente
            and not nao_citados,
        }
    return medido
