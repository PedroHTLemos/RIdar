import pytest

from eval.juiz import (
    JuizInvalido,
    interpretar_citacao,
    interpretar_fidelidade,
    interpretar_numero,
    julgar_fidelidade,
)
from eval.metricas import hit_at_k, matriz_recusa, percentil, proporcao
from ridar.clients.deepseek import LLMReply


class ClienteFalso:
    def __init__(self, conteudo: str) -> None:
        self.conteudo = conteudo
        self.mensagens: list[list[dict[str, str]]] = []

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        self.mensagens.append(messages)
        return LLMReply(content=self.conteudo, input_tokens=10, output_tokens=5, cache_hit_tokens=0)


def test_fidelidade_json_valido() -> None:
    f = interpretar_fidelidade('{"fiel": false, "afirmacoes_sem_suporte": ["lucro de 10"]}')
    assert f.fiel is False and f.sem_suporte == ["lucro de 10"]


@pytest.mark.parametrize(
    "conteudo",
    [
        "não é json",
        "[]",
        '{"fiel": "sim", "afirmacoes_sem_suporte": []}',
        '{"fiel": true, "afirmacoes_sem_suporte": "x"}',
        '{"fiel": true, "afirmacoes_sem_suporte": ["x"]}',
    ],
)
def test_fidelidade_fora_do_formato_levanta(conteudo: str) -> None:
    with pytest.raises(JuizInvalido):
        interpretar_fidelidade(conteudo)


def test_numero_e_citacao_formato() -> None:
    v = interpretar_numero(
        '{"valor_correto": true, "escala_correta": false, "sinal_correto": true}'
    )
    assert v.valor_correto is True and v.escala_correta is False
    assert interpretar_citacao('{"contem_numero": true}') is True
    with pytest.raises(JuizInvalido):
        interpretar_citacao('{"contem_numero": "sim"}')


def test_juiz_de_fidelidade_nao_recebe_a_resposta_esperada() -> None:
    cliente = ClienteFalso('{"fiel": true, "afirmacoes_sem_suporte": []}')
    julgar_fidelidade(cliente, "Qual a receita?", "R$ 10 mil [1].", ["trecho um"])
    texto = " ".join(m["content"] for m in cliente.mensagens[0])
    assert "R$ 10 mil [1]." in texto and "trecho um" in texto
    assert "resposta_esperada" not in texto


def test_hit_at_k_estrito_e_por_pagina() -> None:
    recuperados = [
        {"chunk_id": 9, "ticker": "WEGE3", "trimestre": "3T26", "pagina": 2},
        {"chunk_id": 7, "ticker": "WEGE3", "trimestre": "3T26", "pagina": 5},
    ]
    acerto = hit_at_k(7, "WEGE3", "3T26", 5, recuperados)
    assert acerto.estrito and acerto.pagina and acerto.posicao == 2
    outra_pagina = hit_at_k(99, "WEGE3", "3T26", 5, recuperados)
    assert outra_pagina.estrito is False and outra_pagina.pagina is True
    assert outra_pagina.posicao is None
    fora = hit_at_k(99, "WEGE3", "3T26", 8, recuperados)
    assert fora.estrito is False and fora.pagina is False


def test_matriz_de_recusa() -> None:
    casos = [
        (True, True, "quarter_not_in_base", "quarter_not_in_base"),  # certo e motivo certo
        (True, True, "no_relevant_context", "quarter_not_in_base"),  # recusou, motivo errado
        (True, False, None, "company_not_in_base"),  # respondeu quando devia recusar
        (False, True, "no_relevant_context", None),  # recusou indevidamente
        (False, False, None, None),  # respondeu certo
    ]
    m = matriz_recusa(casos)
    assert (m.recusou_correto, m.respondeu_indevido, m.recusou_indevido, m.respondeu_correto) == (
        2,
        1,
        1,
        1,
    )
    assert m.motivo_certo == 1 and m.recusas_esperadas == 3


def test_percentis_e_proporcao() -> None:
    valores = [100.0, 200.0, 300.0, 400.0, 500.0]
    assert percentil(valores, 50) == 300.0
    assert percentil(valores, 95) == pytest.approx(480.0)
    assert percentil([], 50) is None
    assert proporcao(0, 0) is None and proporcao(1, 4) == 0.25
