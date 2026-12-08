"""Consulta full-text da pergunta. Função pura, sem banco nem rede.

Uma pergunta em linguagem natural quase nunca tem todas as palavras no mesmo trecho, então a
consulta é um OR dos lexemas: 'receita | líquida'. Saem as stopwords e os trechos que já
viraram filtro (trimestre, ticker, nome da empresa), que a busca vetorial já restringe.
"""

import re
from collections.abc import Sequence

from ridar.rag.query import NomeEmpresa, spans_de_filtros

# Palavras de pergunta e de ligação. Não são stopwords do Postgres: o dicionário 'portuguese'
# não tira 'qual' nem 'quanto' de forma confiável, e o ranking ficaria dominado por eles.
STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "as", "o", "os", "um", "uma", "uns", "umas", "e", "ou", "de", "do", "da", "dos",
        "das", "em", "no", "na", "nos", "nas", "ao", "aos", "à", "às", "por", "para", "pra",
        "pelo", "pela", "pelos", "pelas", "com", "sem", "sobre", "se", "que", "qual", "quais",
        "quanto", "quanta", "quantos", "quantas", "como", "quando", "onde", "foi", "foram",
        "ser", "sido", "é", "são", "era", "eram", "teve", "tiveram", "tem", "têm", "ter",
        "houve", "há", "seu", "sua", "seus", "suas", "este", "esta", "esse", "essa", "isso",
        "isto", "aquele", "aquela", "trimestre", "the",
    }
)  # fmt: skip

_PALAVRA_RE = re.compile(r"[^\W\d_]+")


def montar_consulta(pergunta: str, *, nomes: Sequence[NomeEmpresa]) -> str:
    """Expressão para to_tsquery('portuguese', ...): lexemas unidos por OR, sem aspas extras.

    Devolve string vazia se não sobra nenhum termo (pergunta só com stopwords ou só com filtros).
    Cada lexema é só letras (sem dígitos nem pontuação), então entra entre aspas simples sem
    risco de quebrar a sintaxe do tsquery.
    """
    partes: list[str] = []
    ultimo = 0
    for inicio, fim in spans_de_filtros(pergunta, nomes):
        partes.append(pergunta[ultimo:inicio])
        partes.append(" ")
        ultimo = fim
    partes.append(pergunta[ultimo:])
    restante = "".join(partes).lower()

    termos: dict[str, None] = {}
    for palavra in _PALAVRA_RE.findall(restante):
        if len(palavra) >= 2 and palavra not in STOPWORDS:
            termos.setdefault(palavra, None)
    return " | ".join(f"'{t}'" for t in termos)
