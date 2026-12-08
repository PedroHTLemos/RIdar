"""Número de uma resposta em português: magnitude, escala e sinal. Funções puras, sem rede.

Formato: "." separa milhares e "," separa decimais. Escala é a palavra que segue o número
(mil, milhão(ões), bilhão(ões)). Sinal vem de parênteses, de "-" ou de "negativo/negativa"
na mesma oração. A comparação aceita arredondamento coerente: 8,9 bilhões bate com
8.943,6 milhões, e 9,0 bilhões não bate.
"""

import re
from dataclasses import dataclass, replace

_NUMERO = re.compile(r"(?<![\w.,])(\()?(-)?(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(\))?(%)?(?!\w)")
_ESCALA_DEPOIS = re.compile(r"^\s*(mil|milh\w*|bilh\w*)\b", re.IGNORECASE)
_NEGATIVO_PALAVRA = re.compile(r"\b(negativ[oa]s?|preju[íi]zo)\b", re.IGNORECASE)
_DESPESA = re.compile(r"despesa|custo", re.IGNORECASE)
# Sinal junto da moeda: "-R$ 1.526" e "(R$ 1.526)". O hífen tem que colar na moeda, para não
# confundir com o traço de lista ("- R$ 1.526").
_SINAL_ANTES_DA_MOEDA = re.compile(r"(?<![\w.,])-(?:R\$|US\$)\s?$")
_PARENTESE_ANTES_DA_MOEDA = re.compile(r"\((?:R\$|US\$)\s?$")
# Unidade declarada no trecho ("Unidade: R$ milhões"): vale para os números sem escala escrita.
_UNIDADE_DECLARADA = re.compile(r"Unidade:\s*(?:R\$|US\$)\s*(milh\w*|bilh\w*|mil)\b", re.IGNORECASE)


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
        antes = texto[: m.start()]
        negativo = (m.group(1) is not None and m.group(5) is not None) or m.group(2) is not None
        negativo = negativo or _SINAL_ANTES_DA_MOEDA.search(antes) is not None
        negativo = negativo or (
            _PARENTESE_ANTES_DA_MOEDA.search(antes) is not None and m.group(5) is not None
        )
        negativo = negativo or _NEGATIVO_PALAVRA.search(_clausula(antes)) is not None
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


def _mesma_ordem(ref: Valor, cand: Valor) -> bool:
    """Escala certa quando a magnitude não erra por fator de mil ou mais."""
    r, c = ref.magnitude, cand.magnitude
    if r == 0 or c == 0:
        return r == c
    return 1 / 1000 < c / r < 1000


def _sinal_ok(ref: Valor, cand: Valor, despesa: bool) -> bool:
    """Sinal errado só quando inverte o sentido. Em linha de despesa ou custo, o valor entre
    parênteses da referência é só a forma de apresentar, e a resposta 'despesa de X' conta."""
    if ref.negativo == cand.negativo:
        return True
    return despesa and ref.negativo and not cand.negativo


def comparar(referencia: str, resposta: str, contexto: str = "") -> Comparacao:
    """Confronta a resposta com a referência (resposta_esperada_pdf ou resposta_esperada).

    `contexto` é a pergunta: diz se a linha é de despesa ou custo (ver _sinal_ok).
    Decide sozinho quando há candidatos que batem com a referência e concordam no sinal.
    Sem número, com vários candidatos sem acerto, ou com candidatos que batem e discordam no
    sinal, o parser não decide e o juiz é chamado.
    """
    refs = extrair(referencia)
    if not refs:
        return Comparacao(False, "referencia_sem_numero", None, None, None, None)
    ref = refs[0]
    despesa = _DESPESA.search(f"{contexto} {referencia}") is not None
    cands = extrair(resposta)
    if not cands:
        return Comparacao(False, "sem_numero", None, None, None, None)
    batem = [c for c in cands if _bate(ref, c)]
    if not batem:
        if len(cands) == 1:
            c = cands[0]
            return Comparacao(
                True,
                "valor_diferente",
                False,
                _mesma_ordem(ref, c),
                _sinal_ok(ref, c, despesa),
                c,
            )
        return Comparacao(False, "varios_candidatos_sem_acerto", None, None, None, None)
    if len({_sinal_ok(ref, c, despesa) for c in batem}) > 1:
        return Comparacao(False, "candidatos_conflitantes", None, None, None, None)
    escolhido = batem[0]
    return Comparacao(
        decidido=True,
        motivo="bate",
        valor_certo=True,
        escala_certa=_mesma_ordem(ref, escolhido),
        sinal_certo=_sinal_ok(ref, escolhido, despesa),
        candidato=escolhido,
    )


def _escala_declarada(texto: str) -> int | None:
    """Escala da unidade declarada no trecho, se houver. Vale para os números sem escala escrita."""
    m = _UNIDADE_DECLARADA.search(texto)
    return _escala(m.group(1)) if m else None


def _candidatos(cand: Valor, ref: Valor, declarada: int | None) -> list[Valor]:
    """Como ler o número do trecho para compará-lo com a referência. Escala escrita vale como está
    ("R$ 38,6 bilhões"). Sem escala escrita, vale a unidade declarada no trecho; sem ela, a
    própria escala da referência ou, para referência em milhões, também mil (tabela em R$ mil)."""
    if cand.escala != 1 or cand.percentual:
        return [cand]
    if declarada is not None:
        return [replace(cand, escala=declarada)]
    escalas = {ref.escala, 10**3} if ref.escala == 10**6 else {ref.escala}
    return [replace(cand, escala=e) for e in escalas]


def _mesmo_valor_em_alguma_escala(ref: Valor, cand: Valor, declarada: int | None = None) -> bool:
    """O mesmo valor, sem trocar a escala que o número tem escrita: "10.143.555" em tabela de R$ mil
    bate com "R$ 10.143,6 milhões", e "38.613" em tabela de R$ milhões bate com "R$ 38,6 bilhões".
    Escala errada escrita no texto ("10,9 bilhões" para 10.860.809 mil) continua sendo erro."""
    return any(_bate(ref, c) for c in _candidatos(cand, ref, declarada))


def _mesmo_numero_escrito(ref: Valor, cand: Valor) -> bool:
    """Mesmo número como está escrito, sem olhar a unidade ("milhões", "mil"): a tabela declara a
    unidade no cabeçalho e a resposta a repete. Escala errada é medida em outro lugar."""
    tol_ref = 0.5 * 10 ** (-ref.casas)
    tol_cand = 0.5 * 10 ** (-cand.casas)
    return bool(abs(ref.numero - cand.numero) <= max(tol_ref, tol_cand) + 1e-9)


_MARCADOR_CITACAO = re.compile(r"\[\d+\]")


def numeros_nao_citados(resposta: str, trechos: str) -> list[str]:
    """Valores da resposta, percentuais e absolutos, que nenhum número dos trechos traz.

    Não conta: marcadores de citação ("[2]"), anos soltos ("2026") e o mesmo número escrito de
    outra forma (com ou sem a unidade). Usado na conta feita e na parcial.
    """
    fontes = extrair(trechos)
    declarada = _escala_declarada(trechos)
    resposta = _MARCADOR_CITACAO.sub(" ", resposta)
    return [
        c.texto
        for c in extrair(resposta)
        if not re.fullmatch(r"20\d\d", c.texto)
        and not any(
            _mesmo_valor_em_alguma_escala(c, f, declarada) or _mesmo_numero_escrito(f, c)
            for f in fontes
        )
    ]


def contem_valor(texto: str, referencia: str) -> bool:
    """O texto traz o valor da referência (o primeiro número dela), com o mesmo arredondamento de
    comparar, ou com o mesmo número escrito, com ou sem a unidade."""
    refs = extrair(referencia)
    if not refs:
        return False
    ref = refs[0]
    declarada = _escala_declarada(texto)
    return any(
        _mesmo_valor_em_alguma_escala(ref, c, declarada) or _mesmo_numero_escrito(ref, c)
        for c in extrair(texto)
    )
