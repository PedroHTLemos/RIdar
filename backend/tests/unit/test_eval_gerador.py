import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from eval.amostra import RespostaInvalida, Trecho
from eval.gerador import Gerador, interpretar, montar_mensagens
from eval.orcamento import ConfigEval, Orcamento, OrcamentoEsgotado
from ridar.clients.deepseek import LLMReply
from ridar.rag.budget import Prices
from ridar.rag.query import Quarter


class ClienteFalso:
    def __init__(self, conteudo: str, input_tokens: int = 1000, output_tokens: int = 50) -> None:
        self.conteudo = conteudo
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.chamadas: list[list[dict[str, str]]] = []

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        self.chamadas.append(messages)
        return LLMReply(
            content=self.conteudo,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            cache_hit_tokens=0,
        )


CONFIG = ConfigEval(
    modelo="deepseek-v4-pro",
    precos=Prices(input_per_m=1.32, cached_per_m=0.044, output_per_m=3.96),
    teto_usd=1.0,
    max_input_tokens=4000,
)
TRECHO = Trecho(
    chunk_id=7,
    ticker="WEGE3",
    quarter=Quarter(2026, 3),
    pagina=12,
    kind="table",
    unidade="R$ mil",
    texto="Receita líquida 10.860.809",
)


def _orcamento(tmp_path: Path, teto: float = 1.0) -> Orcamento:
    agora = datetime(2026, 12, 8, tzinfo=UTC)
    return Orcamento(teto, tmp_path / ".gastos.json", agora=lambda: agora)


def test_null_vira_none() -> None:
    assert interpretar('{"item": null}') is None


def test_item_valido_e_lido() -> None:
    texto = json.dumps(
        {
            "item": {
                "pergunta": " Qual foi a receita da WEG no 3T26? ",
                "resposta_esperada": "R$ 10.860.809 mil",
                "tipo": "numero_tabela",
            }
        }
    )
    gerado = interpretar(texto)
    assert gerado is not None
    assert gerado.pergunta == "Qual foi a receita da WEG no 3T26?"
    assert gerado.tipo == "numero_tabela"


@pytest.mark.parametrize(
    "conteudo",
    [
        "",
        "não é json",
        '{"outra": 1}',
        '{"item": "texto"}',
        '{"item": {"pergunta": "", "resposta_esperada": "1", "tipo": "numero_direto"}}',
        '{"item": {"pergunta": "p", "resposta_esperada": "1", "tipo": "inventado"}}',
    ],
)
def test_resposta_fora_do_formato_levanta_respostainvalida(conteudo: str) -> None:
    with pytest.raises(RespostaInvalida):
        interpretar(conteudo)


def test_prompt_pede_json_sem_raciocinio_e_traz_metadados() -> None:
    mensagens = montar_mensagens(TRECHO)
    assert mensagens[0]["role"] == "system"
    assert "json" in mensagens[0]["content"].lower()
    usuario = mensagens[1]["content"]
    assert "Empresa: WEGE3" in usuario
    assert "Trimestre: 3T26" in usuario
    assert "Tipo do trecho: tabela" in usuario
    assert "Unidade declarada: R$ mil" in usuario


def test_gerador_registra_custo_antes_de_ler_a_resposta(tmp_path: Path) -> None:
    cliente = ClienteFalso('{"item": null}', input_tokens=1_000_000, output_tokens=0)
    orcamento = _orcamento(tmp_path)
    gerador = Gerador(cliente, orcamento, CONFIG)
    assert gerador.gerar(TRECHO) is None
    assert orcamento.gasto_usd() == pytest.approx(1.32)
    assert len(cliente.chamadas) == 1


def test_gerador_para_antes_da_chamada_no_teto(tmp_path: Path) -> None:
    cliente = ClienteFalso('{"item": null}')
    orcamento = _orcamento(tmp_path, teto=0.001)
    gerador = Gerador(cliente, orcamento, CONFIG)
    with pytest.raises(OrcamentoEsgotado):
        gerador.gerar(TRECHO)
    assert cliente.chamadas == []
