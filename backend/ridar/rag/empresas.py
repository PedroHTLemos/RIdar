"""Lista de empresas da carteira teórica do Ibovespa (B3), lida de backend/data/empresas_b3.yaml.

A lista só serve para reconhecer, pelo nome, uma empresa que não está na base. Quem decide se a
pergunta é recusada é a checagem da base (KnowledgeBase.check).
"""

from functools import lru_cache
from pathlib import Path

import structlog
import yaml

from ridar.rag.query import NomeEmpresa

log = structlog.get_logger(__name__)

EMPRESAS_B3_PATH = Path(__file__).resolve().parents[2] / "data" / "empresas_b3.yaml"


@lru_cache(maxsize=1)
def nomes_b3() -> tuple[NomeEmpresa, ...]:
    if not EMPRESAS_B3_PATH.exists():
        log.warning("empresas_b3_ausente", caminho=str(EMPRESAS_B3_PATH))
        return ()
    data = yaml.safe_load(EMPRESAS_B3_PATH.read_text(encoding="utf-8"))
    return tuple(
        NomeEmpresa(ticker=e["ticker"], aliases=tuple(e["aliases"]), modo=e["modo"])
        for e in data["empresas"]
        if e["modo"] != "excluido"
    )
