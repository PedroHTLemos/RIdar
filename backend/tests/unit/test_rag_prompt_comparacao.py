"""Prompt v6: regras de comparação e agrupamento dos trechos por lado."""

from ridar.rag.prompt import PROMPT_VERSION, SYSTEM_PROMPT, Excerpt, build_messages


def _ex(n: int, ticker: str, quarter: str, grupo: str | None = None) -> Excerpt:
    return Excerpt(n, ticker, quarter, n, "table", f"texto {n}", grupo)


def test_versao_do_prompt_e_v6_2() -> None:
    assert PROMPT_VERSION == "v6.2-2026-12"


def test_variacao_negativa_sai_com_sinal_de_menos() -> None:
    assert '"-0,1%"' in SYSTEM_PROMPT
    assert "(0,1)%" in SYSTEM_PROMPT


def test_regras_de_comparacao_estao_no_prompt() -> None:
    texto = SYSTEM_PROMPT
    assert "Uma frase por lado" in texto
    assert "AH%" in texto and "Var%" in texto
    assert "Não calcule diferença nem percentual" in texto
    assert "Maior" in texto and "subiu" in texto
    assert "não está na base" in texto
    assert "uns 60 palavras" in texto


def test_redacao_da_comparacao_usa_nome_curto_e_sem_prefixo_de_ticker() -> None:
    texto = SYSTEM_PROMPT
    assert "nome curto da empresa" in texto
    assert "linguagem natural" in texto
    assert "Não comece a frase com ticker" in texto
    assert "em milhões ou bilhões" in texto


def test_regras_da_pergunta_simples_continuam_valendo() -> None:
    assert "moeda e escala" in SYSTEM_PROMPT
    assert "Não opine" in SYSTEM_PROMPT
    assert "1 a 9" in SYSTEM_PROMPT


def test_trechos_de_comparacao_agrupados_por_lado_com_numeracao_continua() -> None:
    excerpts = [
        _ex(1, "WEGE3", "2T26", "WEGE3 · 2T26"),
        _ex(2, "WEGE3", "2T26", "WEGE3 · 2T26"),
        _ex(3, "WEGE3", "3T26", "WEGE3 · 3T26"),
    ]
    user = build_messages("Compare", excerpts)[1]["content"]
    assert user.index("## WEGE3 · 2T26") < user.index("[1] ") < user.index("[2] ")
    assert user.index("## WEGE3 · 3T26") < user.index("[3] ")


def test_lados_ausentes_aparecem_na_mensagem_sem_trecho() -> None:
    excerpts = [_ex(1, "WEGE3", "2T26", "WEGE3 · 2T26")]
    user = build_messages("Compare", excerpts, ausentes=["NATU3 · 2T26"])[1]["content"]
    assert "Lados sem trecho na base: NATU3 · 2T26." in user


def test_pergunta_simples_nao_ganha_cabecalho_de_lado() -> None:
    user = build_messages("Qual?", [_ex(1, "WEGE3", "3T26")])[1]["content"]
    assert "## " not in user
