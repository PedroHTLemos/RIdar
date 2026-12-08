"""Montagem e escrita do conjunto.yaml. Todo item nasce com revisado: false; a revisão é humana."""

from pathlib import Path
from typing import Any

import yaml

from eval.amostra import Sorteado, escala_no_trecho, janela
from eval.recusas import Recusa

CAMPOS = (
    "id",
    "tipo",
    "pergunta",
    "resposta_esperada",
    "resposta_esperada_pdf",
    "escala_no_trecho",
    "ticker",
    "trimestre",
    "pagina",
    "chunk_id",
    "trecho_origem",
    "deve_recusar",
    "motivo_recusa_esperado",
    "revisado",
    "nota_revisao",
)
TIPOS = (
    "numero_direto",
    "numero_tabela",
    "recusa_trimestre",
    "recusa_metrica",
    "recusa_empresa",
    "recusa_opiniao",
)
PREFIXO_TIPO = {"numero_direto": "nd", "numero_tabela": "nt"}


def item_de_sorteado(sorteado: Sorteado, numero: int) -> dict[str, Any]:
    trecho = sorteado.trecho
    prefixo = PREFIXO_TIPO[sorteado.tipo]
    return {
        "id": f"{prefixo}{numero:02d}",
        "tipo": sorteado.tipo,
        "pergunta": sorteado.gerado.pergunta,
        "resposta_esperada": sorteado.gerado.resposta_esperada,
        "resposta_esperada_pdf": None,
        "escala_no_trecho": escala_no_trecho(sorteado.gerado.resposta_esperada, trecho.unidade),
        "ticker": trecho.ticker,
        "trimestre": trecho.rotulo,
        "pagina": trecho.pagina,
        "chunk_id": trecho.chunk_id,
        "trecho_origem": janela(trecho.texto, sorteado.gerado.resposta_esperada),
        "deve_recusar": False,
        "motivo_recusa_esperado": None,
        "revisado": False,
        "nota_revisao": "",
    }


def item_de_recusa(recusa: Recusa) -> dict[str, Any]:
    return {
        "id": recusa.id,
        "tipo": recusa.tipo,
        "pergunta": recusa.pergunta,
        "resposta_esperada": None,
        "resposta_esperada_pdf": None,
        "escala_no_trecho": None,
        "ticker": recusa.ticker,
        "trimestre": recusa.trimestre,
        "pagina": None,
        "chunk_id": None,
        "trecho_origem": None,
        "deve_recusar": True,
        "motivo_recusa_esperado": recusa.motivo,
        "revisado": False,
        "nota_revisao": "",
    }


def validar(itens: list[dict[str, Any]]) -> list[str]:
    """Confere o esquema: campos exatos, tipos conhecidos, ids únicos e coerência da recusa."""
    erros: list[str] = []
    ids = [str(i.get("id")) for i in itens]
    if len(set(ids)) != len(ids):
        erros.append("ids repetidos")
    for item in itens:
        ident = item.get("id", "?")
        if tuple(item.keys()) != CAMPOS:
            erros.append(f"{ident}: campos fora do esquema")
        if item.get("tipo") not in TIPOS:
            erros.append(f"{ident}: tipo desconhecido")
        if not isinstance(item.get("revisado"), bool):
            erros.append(f"{ident}: revisado deve ser true ou false")
        if item.get("deve_recusar"):
            if item.get("resposta_esperada") is not None or not item.get("motivo_recusa_esperado"):
                erros.append(f"{ident}: recusa com resposta ou sem motivo")
            if item.get("escala_no_trecho") is not None or item.get("resposta_esperada_pdf"):
                erros.append(f"{ident}: recusa com escala ou resposta do PDF")
        elif not item.get("resposta_esperada") or item.get("chunk_id") is None:
            erros.append(f"{ident}: pergunta sem resposta esperada ou sem trecho de origem")
        elif not isinstance(item.get("escala_no_trecho"), bool):
            erros.append(f"{ident}: escala_no_trecho deve ser true ou false")
        pdf = item.get("resposta_esperada_pdf")
        if pdf is not None and not (isinstance(pdf, str) and pdf.strip()):
            erros.append(f"{ident}: resposta_esperada_pdf vazia")
    return erros


def escrever(itens: list[dict[str, Any]], caminho: Path) -> None:
    erros = validar(itens)
    if erros:
        raise ValueError("conjunto inválido: " + "; ".join(erros))
    cabecalho = (
        "# Conjunto de avaliação da v2. Gerado por backend/eval/gerar_conjunto.py.\n"
        "# revisado: true = conferido no PDF; nota_revisao registra o que mudou.\n"
    )
    corpo = yaml.safe_dump({"itens": itens}, allow_unicode=True, sort_keys=False, width=100)
    caminho.write_text(cabecalho + corpo, encoding="utf-8")
