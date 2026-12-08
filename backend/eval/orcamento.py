"""Orçamento próprio da avaliação: teto EVAL_BUDGET_USD, gasto em backend/eval/.gastos.json.

Separado do orçamento da demo (ask_logs). Se o arquivo de gastos existir e estiver ilegível,
o erro sobe: zerar o gasto em silêncio poderia estourar o teto.
"""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ridar.clients.deepseek import MAX_OUTPUT_TOKENS
from ridar.core.config import Settings
from ridar.rag.budget import Prices, cost_usd, worst_case_usd
from ridar.rag.service import tokens_estimados

GASTOS_PADRAO = Path(__file__).resolve().parent / ".gastos.json"


class OrcamentoEsgotado(RuntimeError):
    """A próxima chamada, no pior caso, passaria do teto da avaliação."""


@dataclass(frozen=True)
class ConfigEval:
    modelo: str
    precos: Prices
    teto_usd: float


def carregar_config(settings: Settings) -> ConfigEval:
    return ConfigEval(
        modelo=settings.eval_model,
        precos=Prices(
            input_per_m=settings.eval_price_input_per_m,
            cached_per_m=settings.eval_price_input_cached_per_m,
            output_per_m=settings.eval_price_output_per_m,
        ),
        teto_usd=settings.eval_budget_usd,
    )


def margem_da_chamada(precos: Prices, mensagens: list[dict[str, str]]) -> float:
    """Custo máximo desta chamada: a entrada estimada das mensagens (a mesma da demo) e saída
    máxima. Sem teto fixo de contexto."""
    return worst_case_usd(precos, tokens_estimados(mensagens), MAX_OUTPUT_TOKENS, 1)


def custo_da_chamada(
    config: ConfigEval, input_tokens: int, cache_hit_tokens: int, output_tokens: int
) -> float:
    return cost_usd(config.precos, input_tokens, cache_hit_tokens, output_tokens)


class Orcamento:
    def __init__(
        self,
        teto_usd: float,
        arquivo: Path = GASTOS_PADRAO,
        agora: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.teto_usd = teto_usd
        self.arquivo = arquivo
        self._agora = agora

    def _ler(self) -> dict[str, Any]:
        if not self.arquivo.exists():
            return {"total_usd": 0.0, "chamadas": []}
        data = json.loads(self.arquivo.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("total_usd"), int | float):
            raise ValueError(f"arquivo de gastos inválido: {self.arquivo}")
        return data

    def gasto_usd(self) -> float:
        return float(self._ler()["total_usd"])

    def verificar(self, margem: float) -> None:
        """Para antes da chamada se gasto + margem de uma resposta máxima passar do teto."""
        gasto = self.gasto_usd()
        if gasto + margem > self.teto_usd:
            raise OrcamentoEsgotado(
                f"orçamento da avaliação esgotado: gasto US$ {gasto:.4f}, margem de uma "
                f"resposta US$ {margem:.4f}, teto US$ {self.teto_usd:.2f}"
            )

    def registrar(
        self,
        modelo: str,
        input_tokens: int,
        cache_hit_tokens: int,
        output_tokens: int,
        custo: float,
    ) -> None:
        data = self._ler()
        data["total_usd"] = round(float(data["total_usd"]) + custo, 8)
        data["chamadas"].append(
            {
                "quando": self._agora().isoformat(),
                "modelo": modelo,
                "input_tokens": input_tokens,
                "cache_hit_tokens": cache_hit_tokens,
                "output_tokens": output_tokens,
                "custo_usd": round(custo, 8),
            }
        )
        tmp = self.arquivo.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.arquivo)
