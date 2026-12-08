"""Juiz da avaliação: deepseek-v4-pro sem raciocínio, temperatura 0, saída em JSON.

Três usos, cada um com o mínimo de contexto:
- fidelidade: vê a pergunta, a resposta e só os trechos citados. Nunca vê a resposta esperada.
- número: só quando o parser determinístico não decide (ver eval/numeros.py).
- citação: só quando nenhuma citação aponta para a página de origem.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from ridar.clients.deepseek import LLMReply

JUIZ_VERSION = "juiz-v2-2026-12"

SYSTEM_FIDELIDADE = """Você verifica se uma resposta sobre releases de resultados trimestrais é \
fiel aos trechos citados. Responda somente em JSON.

Veja apenas os trechos fornecidos, inteiros, com o cabeçalho de cada um (Seção, Unidade, \
Colunas): é o texto que o assistente viu. A unidade declarada no cabeçalho vale para os números \
da tabela. Uma afirmação é fiel se os trechos a sustentam, com o mesmo \
número, unidade e sinal. Liste em "afirmacoes_sem_suporte" cada afirmação da resposta que os \
trechos não sustentam (lista vazia se todas forem sustentadas).

Formato: {"fiel": true ou false, "afirmacoes_sem_suporte": [texto, ...]}. \
"fiel" é true somente se a lista estiver vazia."""

SYSTEM_NUMERO = """Você compara a resposta de um assistente com um valor de referência. \
Responda somente em JSON.

Considere arredondamento coerente: 8,9 bilhões bate com 8.943,6 milhões, e 9,0 bilhões não bate.
- valor_correto: a magnitude da resposta é a da referência.
- escala_correta: a escala escrita (mil, milhões, bilhões) é a mesma.
- sinal_correto: o sinal (negativo, ou valor entre parênteses) é o mesmo.

Formato: {"valor_correto": bool, "escala_correta": bool, "sinal_correto": bool}."""

SYSTEM_CITACAO = """Você verifica se um trecho contém o valor de uma resposta. Responda somente \
em JSON. Considere arredondamento coerente. Formato: {"contem_numero": bool}."""

SYSTEM_VARIACAO = """Você verifica uma resposta comparativa sobre dois trimestres. Responda \
somente em JSON.
conta_feita = true se a resposta afirma uma variação ou diferença entre os valores que não é a \
variação publicada (ou se afirma variação quando nenhuma foi publicada).
conta_feita = false se a resposta não afirma variação, ou afirma só a variação publicada.
Formato: {"conta_feita": bool}."""


class ClienteJSON(Protocol):
    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply: ...


class JuizInvalido(ValueError):
    """A resposta do juiz não está no formato pedido."""


@dataclass(frozen=True)
class Fidelidade:
    fiel: bool
    sem_suporte: list[str]


@dataclass(frozen=True)
class VeredictoNumero:
    valor_correto: bool
    escala_correta: bool
    sinal_correto: bool


def _json(conteudo: str) -> dict[str, object]:
    try:
        data = json.loads(conteudo)
    except json.JSONDecodeError as exc:
        raise JuizInvalido("juiz não devolveu JSON") from exc
    if not isinstance(data, dict):
        raise JuizInvalido("juiz não devolveu um objeto")
    return data


def interpretar_fidelidade(conteudo: str) -> Fidelidade:
    data = _json(conteudo)
    fiel = data.get("fiel")
    sem = data.get("afirmacoes_sem_suporte")
    if (
        not isinstance(fiel, bool)
        or not isinstance(sem, list)
        or not all(isinstance(x, str) for x in sem)
    ):
        raise JuizInvalido("campos de fidelidade fora do formato")
    if fiel and sem:
        raise JuizInvalido("fiel=true com afirmações sem suporte")
    return Fidelidade(fiel=fiel, sem_suporte=list(sem))


def interpretar_numero(conteudo: str) -> VeredictoNumero:
    data = _json(conteudo)
    campos = ("valor_correto", "escala_correta", "sinal_correto")
    if not all(isinstance(data.get(c), bool) for c in campos):
        raise JuizInvalido("campos do número fora do formato")
    return VeredictoNumero(
        valor_correto=bool(data["valor_correto"]),
        escala_correta=bool(data["escala_correta"]),
        sinal_correto=bool(data["sinal_correto"]),
    )


def interpretar_citacao(conteudo: str) -> bool:
    data = _json(conteudo)
    if not isinstance(data.get("contem_numero"), bool):
        raise JuizInvalido("campo contem_numero fora do formato")
    return bool(data["contem_numero"])


def interpretar_variacao(conteudo: str) -> bool:
    data = _json(conteudo)
    if not isinstance(data.get("conta_feita"), bool):
        raise JuizInvalido("campo conta_feita fora do formato")
    return bool(data["conta_feita"])


def julgar_fidelidade(
    cliente: ClienteJSON, pergunta: str, resposta: str, trechos: Sequence[str]
) -> Fidelidade:
    corpo = "\n\n".join(f"[{n}] {t}" for n, t in enumerate(trechos, start=1)) or "(nenhum trecho)"
    usuario = f"Pergunta: {pergunta}\nResposta: {resposta}\n\nTrechos citados:\n{corpo}"
    reply = cliente.complete_json(
        [
            {"role": "system", "content": SYSTEM_FIDELIDADE},
            {"role": "user", "content": usuario},
        ]
    )
    return interpretar_fidelidade(reply.content)


def julgar_numero(cliente: ClienteJSON, referencia: str, resposta: str) -> VeredictoNumero:
    usuario = f"Referência: {referencia}\nResposta do assistente: {resposta}"
    reply = cliente.complete_json(
        [
            {"role": "system", "content": SYSTEM_NUMERO},
            {"role": "user", "content": usuario},
        ]
    )
    return interpretar_numero(reply.content)


def julgar_citacao(cliente: ClienteJSON, valor: str, trecho: str) -> bool:
    usuario = f"Valor da resposta: {valor}\n\nTrecho:\n{trecho}"
    reply = cliente.complete_json(
        [
            {"role": "system", "content": SYSTEM_CITACAO},
            {"role": "user", "content": usuario},
        ]
    )
    return interpretar_citacao(reply.content)


def julgar_variacao(cliente: ClienteJSON, resposta: str, variacao_publicada: str | None) -> bool:
    publicada = variacao_publicada or "nenhuma (o release não publica variação)"
    usuario = f"Variação publicada: {publicada}\nResposta do assistente: {resposta}"
    reply = cliente.complete_json(
        [
            {"role": "system", "content": SYSTEM_VARIACAO},
            {"role": "user", "content": usuario},
        ]
    )
    return interpretar_variacao(reply.content)
