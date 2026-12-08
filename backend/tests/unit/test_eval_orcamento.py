import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from eval.orcamento import (
    ConfigEval,
    Orcamento,
    OrcamentoEsgotado,
    carregar_config,
    custo_da_chamada,
    margem_usd,
)
from ridar.core.config import Settings
from ridar.rag.budget import Prices


def _config(max_input: int = 4000) -> ConfigEval:
    return ConfigEval(
        modelo="deepseek-v4-pro",
        precos=Prices(input_per_m=1.32, cached_per_m=0.044, output_per_m=3.96),
        teto_usd=1.0,
        max_input_tokens=max_input,
    )


def _agora() -> datetime:
    return datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def test_precos_e_teto_vem_das_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVAL_BUDGET_USD", "0.50")
    monkeypatch.setenv("EVAL_MODEL", "modelo-teste")
    config = carregar_config(Settings())
    assert config.teto_usd == 0.5
    assert config.modelo == "modelo-teste"
    assert config.precos == Prices(input_per_m=1.32, cached_per_m=0.044, output_per_m=3.96)


def test_custo_usa_cache_e_saida() -> None:
    # 1.000.000 de entrada, 500.000 deles em cache; 100.000 de saída.
    custo = custo_da_chamada(_config(), 1_000_000, 500_000, 100_000)
    assert custo == pytest.approx(500_000 * 1.32 / 1e6 + 500_000 * 0.044 / 1e6 + 0.396)


def test_margem_cobre_entrada_maxima_e_1024_de_saida() -> None:
    assert margem_usd(_config(4000)) == pytest.approx((4000 * 1.32 + 1024 * 3.96) / 1_000_000)


def test_orcamento_comeca_zerado_e_acumula(tmp_path: Path) -> None:
    arquivo = tmp_path / ".gastos.json"
    orcamento = Orcamento(1.0, arquivo, agora=_agora)
    assert orcamento.gasto_usd() == 0.0
    orcamento.registrar("deepseek-v4-pro", 1000, 200, 50, 0.01)
    orcamento.registrar("deepseek-v4-pro", 1000, 0, 50, 0.02)
    assert orcamento.gasto_usd() == pytest.approx(0.03)
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    assert len(dados["chamadas"]) == 2
    assert dados["chamadas"][0]["cache_hit_tokens"] == 200


def test_para_antes_de_passar_do_teto(tmp_path: Path) -> None:
    orcamento = Orcamento(0.10, tmp_path / ".gastos.json", agora=_agora)
    orcamento.registrar("m", 1, 0, 1, 0.09)
    orcamento.verificar(0.009)  # 0.099 cabe no teto de 0.10
    with pytest.raises(OrcamentoEsgotado, match="esgotado"):
        orcamento.verificar(0.02)


def test_arquivo_corrompido_nao_zera_o_gasto(tmp_path: Path) -> None:
    arquivo = tmp_path / ".gastos.json"
    arquivo.write_text("{não é json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        Orcamento(1.0, arquivo).gasto_usd()
    arquivo.write_text('{"total_usd": "x"}', encoding="utf-8")
    with pytest.raises(ValueError, match="inválido"):
        Orcamento(1.0, arquivo).verificar(0.0)
