"""Medidas dos itens comparativos. Funções puras, sem banco. O juiz entra só como argumento.

Regras de produto:
- a resposta comparativa traz os dois valores, cada um com sua citação;
- "conta feita": qualquer número da resposta (percentual ou diferença absoluta) que não está nos
  trechos citados nem na variação publicada. Palavras qualitativas ("maior", "subiu") são
  permitidas e não vão para o juiz;
- a citação da variação só conta se for do release do trimestre recente da comparação e se a
  linha "<recente> vs <anterior>" (ou "X") tiver o valor publicado (variacao_release);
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


def _prosa_em_relacao_ao_anterior(texto: str, valor: str, anterior: str) -> bool:
    """Prosa do release do trimestre recente que publica a variação contra o anterior: "aumento de
    6,8% em relação ao 2T26". Só a forma "em relação/frente/com relação a(o)" conta; "superior ao"
    não conta (é o destaque em prosa que o teste de 3T26 recusa)."""
    ant = re.escape(anterior)
    padrao = re.compile(
        rf"(?P<v>[+-]?\(?\d[\d.,]*\)?\s?%)[^%.;]{{0,40}}?"
        rf"(?:em relação|com relação|frente) (?:ao|a|à)\s+{ant}(?![0-9T])",
        re.IGNORECASE,
    )
    return any(contem_valor(m.group("v"), valor) for m in padrao.finditer(texto))


def cita_variacao(
    variacao: dict[str, Any],
    citacoes: Sequence[dict[str, Any]],
    trechos: Sequence[str],
) -> bool:
    """Conta se algum trecho citado é do release do trimestre recente (ticker e trimestre) e tem,
    numa mesma linha, o rótulo "<recente> vs <anterior>" (ou "X", como em "AH% 3T26 vs 2T26" ou
    "Variação (%) 3T26 X 2T26") com o valor publicado, ou uma coluna "D:" (ou "Δ%") logo depois
    das colunas do trimestre recente e do anterior, nessa ordem, com o valor publicado. Também conta
    a prosa do release recente com a variação "em relação ao" trimestre anterior."""
    rec = re.escape(variacao["trimestre"])
    ant = re.escape(variacao["anterior"])
    rotulo = re.compile(rf"(?<![0-9T]){rec}\s+(?:vs|x)\s+{ant}(?![0-9T])", re.IGNORECASE)
    # Coluna de variação logo depois das colunas do trimestre recente e do anterior, nessa ordem,
    # na mesma linha: "3T26: 34.611 | 2T26: 33.488 | D: 3,4%". "D:" depois de outra coluna não vale.
    coluna_d = re.compile(
        rf"(?<![0-9T]){rec}:[^|\n]*\|\s*{ant}:[^|\n]*\|\s*(?:D|Δ%?)\s*:?([^|\n]*)",
        re.IGNORECASE,
    )
    for c, texto in zip(citacoes, trechos, strict=True):
        if c["ticker"] != variacao["ticker"] or c["trimestre"] != variacao["trimestre"]:
            continue
        if _prosa_em_relacao_ao_anterior(texto, variacao["valor"], variacao["anterior"]):
            return True
        for linha in texto.splitlines():
            if rotulo.search(linha) and contem_valor(linha, variacao["valor"]):
                return True
            for achado in coluna_d.finditer(linha):
                if contem_valor(achado.group(1), variacao["valor"]):
                    return True
    return False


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
    citou_variacao: bool | None = None
    if variacao is not None:
        citou_variacao = cita_variacao(variacao, citacoes, trechos)
    medido: dict[str, Any] = {
        "partes": partes_medidas,
        # Só faz sentido para comparação (duas partes); na parcial fica None.
        "ambas_partes_certas": None
        if item["tipo"] == "comparacao_parcial"
        else all(p["valor_certo"] is True and p["citacao_correta"] for p in partes_medidas),
        "variacao": {
            "conta_feita": conta_feita(resposta, publicada, trechos),
            "publicada": publicada,
            "citacao_correta": citou_variacao,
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
