import pytest

from ridar.rag.answer import ModelOutputError, ModelReply, parse_model_reply, validate
from ridar.rag.prompt import PROMPT_VERSION, Excerpt, build_messages


def test_prompt_numbers_excerpts_and_names_the_version() -> None:
    excerpts = [
        Excerpt(1, "WEGE3", "3T26", 1, "table", "Receita Operacional Líquida | 3T26: 10.860.809"),
        Excerpt(2, "WEGE3", "3T26", 3, "text", "Mercado externo cresceu."),
    ]

    messages = build_messages("Qual a receita?", excerpts)

    user = messages[1]["content"]
    assert "[1] WEGE3 · 3T26 · página 1 · tabela" in user
    assert "[2] WEGE3 · 3T26 · página 3 · texto" in user
    assert "Pergunta: Qual a receita?" in user
    assert "json" in messages[0]["content"].lower()
    assert PROMPT_VERSION.startswith("v6")
    assert "moeda e escala" in messages[0]["content"]


def test_prompt_v5_asks_for_short_answers_and_no_table_commentary() -> None:
    system = build_messages("Qual a receita?", [])[0]["content"]

    assert "primeira frase responde à pergunta" in system
    assert "no máximo 2 frases" in system
    assert "Não repita a pergunta" in system
    assert "Não comente a tabela ou o texto" in system
    assert "uma frase curta" in system
    assert "Não liste as empresas" in system


def test_valid_citations_are_kept() -> None:
    reply = ModelReply("A receita foi R$ 10.860.809 mil [1].", False, None, [1])

    verdict = validate(reply, {1, 2})

    assert verdict.refused is False
    assert verdict.cited == [1]
    assert verdict.answer == "A receita foi R$ 10.860.809 mil [1]."


def test_citation_outside_the_excerpts_is_discarded_from_list_and_text() -> None:
    reply = ModelReply("Receita de R$ 10 mil [1] e outro dado [9].", False, None, [1, 9])

    verdict = validate(reply, {1, 2})

    assert verdict.cited == [1]
    assert verdict.answer == "Receita de R$ 10 mil [1] e outro dado."


def test_number_without_any_valid_citation_is_refused() -> None:
    reply = ModelReply("A receita foi R$ 10 mil [7].", False, None, [7])

    verdict = validate(reply, {1, 2})

    assert verdict.refused is True
    assert verdict.refusal_reason == "no_relevant_context"
    assert verdict.answer is None
    assert verdict.cited == []


def test_answer_without_numbers_and_without_citation_is_accepted() -> None:
    verdict = validate(ModelReply("O trecho não trata desse assunto.", False, None, []), {1})

    assert verdict.refused is False
    assert verdict.cited == []


@pytest.mark.parametrize("reason", ["no_relevant_context", "out_of_scope"])
def test_model_refusal_keeps_known_reason(reason: str) -> None:
    verdict = validate(ModelReply(None, True, reason, []), {1})

    assert verdict.refused is True
    assert verdict.refusal_reason == reason


def test_unknown_refusal_reason_becomes_no_relevant_context() -> None:
    verdict = validate(ModelReply("Não consta.", True, "qualquer coisa", []), {1})

    assert verdict.refusal_reason == "no_relevant_context"
    assert verdict.answer == "Não consta."


def test_empty_answer_is_a_refusal() -> None:
    verdict = validate(ModelReply("   ", False, None, [1]), {1})

    assert verdict.refused is True
    assert verdict.refusal_reason == "no_relevant_context"


def test_parse_reads_json_reply() -> None:
    reply = parse_model_reply(
        '{"answer": "X [1].", "refused": false, "reason": null, "cited": [1]}'
    )

    assert reply == ModelReply("X [1].", False, None, [1])


@pytest.mark.parametrize(
    "content",
    ["texto solto", "[1, 2]", '{"answer": "x", "cited": ["1"]}'],
)
def test_parse_rejects_output_outside_the_contract(content: str) -> None:
    with pytest.raises(ModelOutputError):
        parse_model_reply(content)


def test_prompt_asks_for_currency_and_scale_in_numeric_answers() -> None:
    system = build_messages("Qual a receita?", [])[0]["content"]

    assert "US$ 1.320.996 mil" in system
    assert "escala não informada no trecho" in system


def test_scale_exception_only_with_the_same_value_in_a_cited_excerpt() -> None:
    system = build_messages("Qual a receita?", [])[0]["content"]

    assert "outro trecho citado na mesma resposta trouxer o mesmo valor" in system
    assert "Nunca use escala de outra tabela, página ou documento." in system


def test_prompt_names_each_version_of_a_metric_and_never_joins_them_with_or() -> None:
    system = build_messages("Qual o lucro?", [])[0]["content"]

    assert "contábil x recorrente ou gerencial" in system
    assert "ajustado x reportado" in system
    assert "consolidado x controladora" in system
    assert 'Nunca junte duas métricas diferentes com "ou".' in system


def test_prompt_requires_rounding_to_match_before_calling_values_equivalent() -> None:
    system = build_messages("Qual a receita?", [])[0]["content"]

    assert "só pode ser apresentado como equivalente" in system
    assert "a mesma métrica e o arredondamento bater" in system
    assert "R$ 8,9 bilhões, não para R$ 9,0 bilhões" in system
