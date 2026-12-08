"""Esquema dos itens comparativos do conjunto de avaliação (sem rede, sem banco)."""

import copy
from typing import Any

from eval.conjunto import CAMPOS_COMPARATIVO, validar


def _parte(ticker: str, trimestre: str, chunk: int) -> dict[str, Any]:
    return {
        "ticker": ticker,
        "trimestre": trimestre,
        "resposta_esperada": "R$ 1 milhão",
        "pagina": 1,
        "chunk_id": chunk,
        "trecho_origem": "…texto…",
    }


def _comparacao(tipo: str = "comparacao_trimestre") -> dict[str, Any]:
    return {
        "id": "ct99",
        "tipo": tipo,
        "pergunta": "Compare X no 2T26 e no 3T26.",
        "resposta_esperada": "2T26: R$ 1 milhão; 3T26: R$ 1 milhão",
        "resposta_esperada_pdf": None,
        "escala_no_trecho": None,
        "ticker": None,
        "trimestre": None,
        "pagina": None,
        "chunk_id": None,
        "trecho_origem": None,
        "deve_recusar": False,
        "motivo_recusa_esperado": None,
        "revisado": False,
        "nota_revisao": "",
        "partes": [_parte("WEGE3", "2T26", 1), _parte("WEGE3", "3T26", 2)],
        "variacao_release": None,
        "lado_ausente": None,
    }


def _parcial() -> dict[str, Any]:
    item = _comparacao("comparacao_parcial")
    item["partes"] = [_parte("WEGE3", "2T26", 1)]
    item["lado_ausente"] = {"ticker": "NATU3", "trimestre": "2T26"}
    return item


def test_comparacao() -> None:
    assert validar([_comparacao()]) == []


def test_parcial_valido() -> None:
    assert validar([_parcial()]) == []


def test_campos_do_comparativo_sao_exatos() -> None:
    assert tuple(_comparacao().keys()) == CAMPOS_COMPARATIVO


def test_comparacao_com_uma_parte_so_falha() -> None:
    item = _comparacao()
    item["partes"] = item["partes"][:1]
    assert any("duas partes" in e for e in validar([item]))


def test_comparacao_com_mesmo_lado_duas_vezes_falha() -> None:
    item = _comparacao()
    item["partes"] = [_parte("WEGE3", "2T26", 1), _parte("WEGE3", "2T26", 2)]
    assert any("duas partes distintas" in e for e in validar([item]))


def test_parcial_sem_lado_ausente_falha() -> None:
    item = _parcial()
    item["lado_ausente"] = None
    assert any("lado_ausente" in e for e in validar([item]))


def test_lado_ausente_em_comparacao_falha() -> None:
    item = _comparacao()
    item["lado_ausente"] = {"ticker": "NATU3", "trimestre": "2T26"}
    assert any("só existe no parcial" in e for e in validar([item]))


def test_parte_sem_chunk_falha() -> None:
    item = _comparacao()
    item["partes"][0]["chunk_id"] = None
    assert any("sem trecho de origem" in e for e in validar([item]))


def test_parte_com_campo_extra_falha() -> None:
    item = _comparacao()
    item["partes"][0]["extra"] = 1
    assert any("parte fora do esquema" in e for e in validar([item]))


def test_variacao_fora_do_formato_falha() -> None:
    item = _comparacao()
    item["variacao_release"] = {"valor": "7,1%"}
    assert any("variacao_release" in e for e in validar([item]))


def test_comparativo_nao_pode_ser_recusa() -> None:
    item = copy.deepcopy(_comparacao())
    item["deve_recusar"] = True
    assert any("não é recusa" in e for e in validar([item]))


def _item_com_alternativa(alternativa: dict[str, object]) -> dict[str, object]:
    item = _comparacao()
    partes = item["partes"]
    assert isinstance(partes, list)
    partes[0]["alternativas"] = [alternativa]
    return item


def test_alternativa_valida_passa() -> None:
    alt = {
        "resposta_esperada": "R$ 708,8 milhões",
        "pagina": 6,
        "chunk_id": 855,
        "trecho_origem": "EBITDA 2T26 Ajustado: 708,8",
    }
    assert validar([_item_com_alternativa(alt)]) == []


def test_alternativa_sem_chunk_nao_passa() -> None:
    alt = {
        "resposta_esperada": "R$ 708,8 milhões",
        "pagina": 6,
        "chunk_id": None,
        "trecho_origem": "EBITDA 2T26 Ajustado: 708,8",
    }
    assert validar([_item_com_alternativa(alt)]) != []


def test_alternativa_com_campo_extra_nao_passa() -> None:
    alt = {
        "resposta_esperada": "R$ 708,8 milhões",
        "pagina": 6,
        "chunk_id": 855,
        "trecho_origem": "x",
        "ticker": "MGLU3",
    }
    assert validar([_item_com_alternativa(alt)]) != []
