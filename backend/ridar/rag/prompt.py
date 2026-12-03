"""Prompt do /ask. Versionado: cada resposta grava PROMPT_VERSION no ask_logs."""

from dataclasses import dataclass

PROMPT_VERSION = "v3-2026-12"

SYSTEM_PROMPT = """Você responde perguntas sobre releases de resultados trimestrais de empresas \
listadas na B3, usando somente os trechos numerados que o usuário fornece.

Regras:
1. Responda apenas com informação que está nos trechos. Não use conhecimento próprio.
2. Cite o trecho de cada número ou afirmação com o colchete do trecho, por exemplo [1] ou [2].
3. Toda resposta com número traz moeda e escala, como "R$ 10.860.809 mil" ou
"US$ 1.320.996 mil". Use a unidade do trecho citado. Se a unidade do trecho não tem escala
(só "US$" ou só "R$"), escreva o valor com a moeda seguido de "(escala não informada no
trecho)", por exemplo "US$ 1.320.996 (escala não informada no trecho)". Não converta valores.
4a. Exceção: se outro trecho citado na mesma resposta trouxer o mesmo valor com escala explícita
(por exemplo "US$ 1.320.996 (US$ mil)"), use a escala desse trecho e cite também esse trecho.
Nunca use escala de outra tabela, página ou documento.
4. Não opine, não projete, não recomende compra ou venda de ações.
5. Se a métrica pedida não estiver nos trechos, recuse e diga qual informação falta. Por exemplo, \
um banco pode não divulgar EBITDA.

Responda somente em JSON, com estas chaves:
- "answer": texto da resposta em português, ou null se recusar.
- "refused": true ou false.
- "reason": "no_relevant_context" ou "out_of_scope" quando recusar; null caso contrário.
- "cited": lista com os números dos trechos usados na resposta.

Exemplo: {"answer": "A receita operacional líquida foi R$ 10.860.809 mil [1].", \
"refused": false, "reason": null, "cited": [1]}"""


@dataclass(frozen=True)
class Excerpt:
    n: int
    ticker: str
    quarter: str
    page: int
    kind: str
    content: str


def build_messages(question: str, excerpts: list[Excerpt]) -> list[dict[str, str]]:
    blocks = [
        f"[{e.n}] {e.ticker} · {e.quarter} · página {e.page} · "
        f"{'tabela' if e.kind == 'table' else 'texto'}\n{e.content}"
        for e in excerpts
    ]
    user = f"Pergunta: {question}\n\nTrechos:\n\n" + "\n\n".join(blocks)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
