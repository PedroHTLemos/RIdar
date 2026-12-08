"""Configuração da busca: o padrão é vetorial, e SEARCH_MODE só liga o híbrido se pedido."""

import pytest
from pydantic import ValidationError

from ridar.core.config import Settings


def test_search_mode_padrao_e_vetorial(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SEARCH_MODE", raising=False)
    assert Settings(_env_file=None).search_mode == "vetorial"  # type: ignore[call-arg]


def test_search_mode_hibrida_vem_da_variavel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEARCH_MODE", "hibrida")
    assert Settings(_env_file=None).search_mode == "hibrida"  # type: ignore[call-arg]


def test_search_mode_desconhecido_falha(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEARCH_MODE", "fts")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]
