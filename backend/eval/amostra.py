"""Sorteio dos trechos do conjunto: semente fixa, estratificado por ticker e trimestre.

Funções puras, sem banco nem rede. O gerador entra como função, para os testes usarem um falso.
"""

import random
import re
from collections.abc import Callable
from dataclasses import dataclass

from ridar.rag.query import Quarter

MIN_CARACTERES = 200
JANELA_CARACTERES = 400
# Quantos trechos entram no mesmo prompt: o teto do custo parte do limite de entrada.
MAX_CARACTERES_PROMPT = 3000

TIPO_PARA_KIND = {"numero_direto": "text", "numero_tabela": "table"}
# Alvo do conjunto: 18 numero_direto + 9 numero_tabela, distribuídos entre as 4 empresas.
QUOTAS: dict[str, dict[str, int]] = {
    "numero_direto": {"WEGE3": 5, "MGLU3": 5, "ITUB4": 4, "PETR4": 4},
    "numero_tabela": {"WEGE3": 2, "MGLU3": 2, "ITUB4": 3, "PETR4": 2},
}

_NUMERO = re.compile(r"\d+(?:[.,]\d+)*")


class RespostaInvalida(ValueError):
    """A resposta do modelo não pôde ser lida: o trecho é descartado, sem parar o sorteio."""


class FaltaTrechos(RuntimeError):
    """O sorteio esgotou os trechos elegíveis de um tipo e ticker antes de atingir a cota."""


@dataclass(frozen=True)
class Trecho:
    chunk_id: int
    ticker: str
    quarter: Quarter
    pagina: int
    kind: str
    unidade: str | None
    texto: str

    @property
    def rotulo(self) -> str:
        return self.quarter.label


@dataclass(frozen=True)
class Gerado:
    pergunta: str
    resposta_esperada: str
    tipo: str


@dataclass(frozen=True)
class Sorteado:
    tipo: str
    trecho: Trecho
    gerado: Gerado


def trecho_elegivel(texto: str) -> bool:
    """Descarta trecho curto demais ou sem nenhum número."""
    return len(texto.strip()) >= MIN_CARACTERES and re.search(r"\d", texto) is not None


def ordenar_estratificado(trechos: list[Trecho], seed: int) -> list[Trecho]:
    """Embaralha dentro de cada trimestre (com a semente) e intercala os trimestres."""
    rng = random.Random(seed)
    grupos: dict[str, list[Trecho]] = {}
    for trecho in sorted(trechos, key=lambda t: t.chunk_id):
        grupos.setdefault(trecho.rotulo, []).append(trecho)
    for grupo in grupos.values():
        rng.shuffle(grupo)
    ordem: list[Trecho] = []
    while any(grupos.values()):
        for rotulo in sorted(grupos):
            if grupos[rotulo]:
                ordem.append(grupos[rotulo].pop())
    return ordem


def montar_pools(
    trechos: list[Trecho], seed: int, quotas: dict[str, dict[str, int]] = QUOTAS
) -> dict[tuple[str, str], list[Trecho]]:
    """Uma fila ordenada por (tipo, ticker). Cada fila tem só trechos do kind que o tipo pede."""
    pools: dict[tuple[str, str], list[Trecho]] = {}
    for tipo, por_ticker in quotas.items():
        for ticker in por_ticker:
            candidatos = [
                t for t in trechos if t.ticker == ticker and t.kind == TIPO_PARA_KIND[tipo]
            ]
            pools[(tipo, ticker)] = ordenar_estratificado(candidatos, seed)
    return pools


def numero_no_trecho(resposta: str, texto: str) -> bool:
    """Todo número da resposta esperada aparece no trecho, exatamente como escrito."""
    numeros = _NUMERO.findall(resposta)
    return bool(numeros) and all(
        re.search(rf"(?<![\d.,]){re.escape(n)}(?!\d|[.,]\d)", texto) is not None for n in numeros
    )


_ESCALA = re.compile(r"\b(mil|milh(?:ão|ões)|bilh(?:ão|ões))\b", re.IGNORECASE)


def escala_no_trecho(resposta: str, unidade: str | None) -> bool:
    """True se o /ask vê a escala do número: a linha 'Unidade:' do chunk, a escala escrita na
    própria resposta, ou um percentual (que não tem escala)."""
    return "%" in resposta or unidade is not None or _ESCALA.search(resposta) is not None


def janela(texto: str, resposta: str, limite: int = JANELA_CARACTERES) -> str:
    """Até `limite` caracteres do trecho, centrados no primeiro número da resposta."""
    if len(texto) <= limite:
        return texto
    numeros = _NUMERO.findall(resposta)
    pos = texto.find(numeros[0]) if numeros else -1
    inicio = max(0, pos - limite // 3) if pos >= 0 else 0
    fim = min(len(texto), inicio + limite)
    inicio = max(0, fim - limite)
    prefixo = "…" if inicio > 0 else ""
    sufixo = "…" if fim < len(texto) else ""
    return f"{prefixo}{texto[inicio:fim].strip()}{sufixo}"


def executar_sorteio(
    pools: dict[tuple[str, str], list[Trecho]],
    gerar: Callable[[Trecho], Gerado | None],
    quotas: dict[str, dict[str, int]] = QUOTAS,
) -> tuple[list[Sorteado], int]:
    """Percorre cada fila até cumprir a cota. Descarta o trecho se o gerador devolver null,
    se o tipo não bater, se o número não estiver no trecho ou se a resposta não puder ser lida.

    Devolve os itens aceitos e a contagem de descartes.
    """
    aceitos: list[Sorteado] = []
    descartes = 0
    for tipo, por_ticker in quotas.items():
        for ticker, cota in por_ticker.items():
            fila = pools[(tipo, ticker)]
            feitos = 0
            while feitos < cota:
                if not fila:
                    raise FaltaTrechos(f"sem trechos suficientes para {tipo} em {ticker}")
                trecho = fila.pop(0)
                try:
                    gerado = gerar(trecho)
                except RespostaInvalida:
                    descartes += 1
                    continue
                if (
                    gerado is None
                    or gerado.tipo != tipo
                    or not numero_no_trecho(gerado.resposta_esperada, trecho.texto)
                ):
                    descartes += 1
                    continue
                aceitos.append(Sorteado(tipo, trecho, gerado))
                feitos += 1
    return aceitos, descartes
