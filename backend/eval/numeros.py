"""Número de uma resposta em português: magnitude, escala e sinal. Funções puras, sem rede.

Formato: "." separa milhares e "," separa decimais. Escala é a palavra que segue o número
(mil, milhão(ões), bilhão(ões)). Sinal vem de parênteses, de "-" ou de "negativo/negativa"
na mesma oração. A comparação aceita arredondamento coerente: 8,9 bilhões bate com
8.943,6 milhões, e 9,0 bilhões não bate.
"""

import re
from dataclasses import dataclass

_NUMERO = re.compile(r"(?<![\w.,])(\()?(-)?(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(\))?(%)?(?!\w)")
_ESCALA_DEPOIS = re.compile(r"^\s*(mil|milh\w*|bilh\w*)\b", re.IGNORECASE)
_NEGATIVO_PALAVRA = re.compile(r"\bnegativ[oa]s?\b", re.IGNORECASE)


@dataclass(frozen=True)
class Valor:
    texto: str
    numero: float  # como escrito, sem escala e sem sinal
    escala: int  # 1, 10**3, 10**6 ou 10**9
    casas: int  # casas decimais escritas
    negativo: bool
    percentual: bool

    @property
    def magnitude(self) -> float:
        return self.numero * self.escala


@dataclass(frozen=True)
class Comparacao:
    decidido: bool  # False: o parser não decide e o juiz deve olhar
    motivo: str
    valor_certo: bool | None
    escala_certa: bool | None
    sinal_certo: bool | None
    candidato: Valor | None


def _escala(palavra: str) -> int:
    p = palavra.lower()
    if p.startswith("bilh"):
        return 10**9
    if p.startswith("milh"):
        return 10**6
    return 10**3


def _clausula(antes: str) -> str:
    """Trecho da mesma oração que precede o número (depois do último ponto ou ponto e vírgula)."""
    return re.split(r";|\.\s", antes)[-1]


def extrair(texto: str) -> list[Valor]:
    valores: list[Valor] = []
    for m in _NUMERO.finditer(texto):
        parte = m.group(3).replace(".", "")
        decimais = m.group(4) or ""
        numero = float(f"{parte}.{decimais}") if decimais else float(parte)
        percentual = m.group(6) is not None
        escala = 1
        if not percentual:
            depois = _ESCALA_DEPOIS.match(texto[m.end() :])
            if depois is not None:
                escala = _escala(depois.group(1))
        negativo = (m.group(1) is not None and m.group(5) is not None) or m.group(2) is not None
        negativo = negativo or _NEGATIVO_PALAVRA.search(_clausula(texto[: m.start()])) is not None
        valores.append(
            Valor(
                texto=m.group(0).strip(),
                numero=numero,
                escala=escala,
                casas=len(decimais),
                negativo=negativo,
                percentual=percentual,
            )
        )
    return valores


def _bate(ref: Valor, cand: Valor) -> bool:
    """Mesma magnitude, com tolerância do arredondamento de cada lado (o maior dos dois)."""
    tol_ref = 0.5 * 10 ** (-ref.casas) * ref.escala
    tol_cand = 0.5 * 10 ** (-cand.casas) * cand.escala
    return bool(abs(ref.magnitude - cand.magnitude) <= max(tol_ref, tol_cand) + 1e-6)


def comparar(referencia: str, resposta: str) -> Comparacao:
    """Confronta a resposta com a referência (resposta_esperada_pdf ou resposta_esperada).

    Decide sozinho quando há um único conjunto de candidatos que bate com a referência.
    Sem número, ou com candidatos que batem e discordam em escala ou sinal, o parser não
    decide e o juiz é chamado.
    """
    refs = extrair(referencia)
    if not refs:
        return Comparacao(False, "referencia_sem_numero", None, None, None, None)
    ref = refs[0]
    cands = extrair(resposta)
    if not cands:
        return Comparacao(False, "sem_numero", None, None, None, None)
    batem = [c for c in cands if _bate(ref, c)]
    if not batem:
        if len(cands) == 1:
            return Comparacao(True, "valor_diferente", False, False, None, cands[0])
        return Comparacao(False, "varios_candidatos_sem_acerto", None, None, None, None)
    assinaturas = {(c.escala, c.negativo) for c in batem}
    if len(assinaturas) > 1:
        return Comparacao(False, "candidatos_conflitantes", None, None, None, None)
    escolhido = batem[0]
    return Comparacao(
        decidido=True,
        motivo="bate",
        valor_certo=True,
        escala_certa=escolhido.escala == ref.escala,
        sinal_certo=escolhido.negativo == ref.negativo,
        candidato=escolhido,
    )
