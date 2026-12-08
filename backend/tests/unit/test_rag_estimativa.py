from ridar.clients.deepseek import MAX_OUTPUT_TOKENS
from ridar.rag.budget import Prices, worst_case_usd
from ridar.rag.prompt import Excerpt, build_messages
from ridar.rag.service import MAX_LLM_ATTEMPTS, TOKENS_POR_CARACTERE, tokens_estimados

# Maior razão entre entrada real e caracteres nas rodadas v3-filtro-empresa e v3-comparacoes
# (64 itens respondidos; calibragem em backend/eval/calibragem.py).
FATOR_MEDIDO = 0.52
PRECOS = Prices(input_per_m=0.14, cached_per_m=0.028, output_per_m=0.28)


def _mensagens(lados: int, trechos: int, caracteres: int) -> list[dict[str, str]]:
    excerpts = [
        Excerpt(
            n=lado * trechos + i + 1,
            ticker="WEGE3",
            quarter="2T26",
            page=i + 1,
            kind="text",
            content="x" * caracteres,
            grupo=f"LADO{lado} · 2T26",
        )
        for lado in range(lados)
        for i in range(trechos)
    ]
    return build_messages("Pergunta de comparação entre quatro lados?", excerpts)


def test_estimativa_cobre_o_fator_medido_nas_rodadas() -> None:
    mensagens = _mensagens(lados=1, trechos=1, caracteres=3000)
    chars = sum(len(m["content"]) for m in mensagens)
    assert tokens_estimados(mensagens) >= FATOR_MEDIDO * chars
    assert TOKENS_POR_CARACTERE >= FATOR_MEDIDO


def test_quatro_lados_oito_trechos_nao_tem_teto_na_reserva() -> None:
    mensagens = _mensagens(lados=4, trechos=8, caracteres=1500)
    chars = sum(len(m["content"]) for m in mensagens)
    estimativa = tokens_estimados(mensagens)

    # Acima do teto antigo de 12000 tokens: a reserva não pode ser cortada nele.
    assert estimativa > 12000
    assert estimativa >= FATOR_MEDIDO * chars
    reserva = worst_case_usd(PRECOS, estimativa, MAX_OUTPUT_TOKENS, MAX_LLM_ATTEMPTS)
    reserva_com_teto = worst_case_usd(PRECOS, 12000, MAX_OUTPUT_TOKENS, MAX_LLM_ATTEMPTS)
    assert reserva > reserva_com_teto


def test_calibragem_resumo_e_razao() -> None:
    from eval.calibragem import (
        Amostra,
        estimativa_antiga,
        razao,
        resumo,
        tokens_por_caractere_medido,
    )

    assert estimativa_antiga(3000) == 1001
    assert razao(estimado=50, real=100) == 0.5
    assert resumo([0.5, 1.0, 2.0]) == {"minimo": 0.5, "mediana": 1.0, "maximo": 2.0}
    amostras = [
        Amostra("r", "a", real=520, caracteres=1000),
        Amostra("r", "b", real=300, caracteres=1000),
    ]
    assert tokens_por_caractere_medido(amostras) == 0.52
