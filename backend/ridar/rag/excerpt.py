"""Trecho mostrado em cada fonte: a janela do chunk que contém o valor citado na resposta.

O chunk começa com um cabeçalho técnico (Seção, Tabela, Unidade, Colunas). Ele sai do trecho.
Se a frase do marcador [n] tem um número que aparece no chunk, a janela é centrada nele.
Se não, o trecho é o início do chunk, sem o cabeçalho.
"""

import re

EXCERPT_MAX_CHARS = 800
_LEAD = 250  # caracteres antes do número, quando a janela é centrada nele
_HEADER_LINE = re.compile(r"^(Seção:|Tabela \d+ da página|Unidade:|Colunas:)")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_NUMBER = re.compile(r"(?<![\w.,])\d[\d.,]*\d(?![\w])|(?<![\w.,])\d(?![\w.,])")


def chunk_unit(content: str) -> str | None:
    """Unidade resolvida pela ingestão, da linha 'Unidade: R$ mil (origem)' do cabeçalho.

    Devolve só o texto da unidade ('R$ mil'), sem a origem entre parênteses. None se o chunk
    não traz a linha (texto corrido, ou tabela sem unidade declarada).
    """
    for line in content.split("\n"):
        stripped = line.strip()
        if stripped.startswith("Unidade:"):
            value = re.sub(r"\s*\(.*\)$", "", stripped[len("Unidade:") :]).strip()
            return value or None
    return None


def strip_header(content: str) -> str:
    lines = content.split("\n")
    while lines and _HEADER_LINE.match(lines[0].strip()):
        lines.pop(0)
    return "\n".join(lines).strip()


def sentence_for_marker(answer: str, n: int) -> str:
    """A frase da resposta que contém o marcador [n], sem os marcadores."""
    marker = f"[{n}]"
    for sentence in _SENTENCE_END.split(answer):
        if marker in sentence:
            return _clean(sentence)
    return _clean(answer)


def _clean(text: str) -> str:
    without_markers = re.sub(r"\[\d+\]", "", text)
    return re.sub(r"\s+([.,;:!?])", r"\1", without_markers).strip()


def numbers_in(text: str) -> list[str]:
    """Números da frase, na ordem em que aparecem, sem repetição."""
    return list(dict.fromkeys(_NUMBER.findall(text)))


def build_excerpt(content: str, answer: str, n: int) -> str:
    body = strip_header(content)
    if len(body) <= EXCERPT_MAX_CHARS:
        return body
    positions = []
    for number in numbers_in(sentence_for_marker(answer, n)):
        match = re.search(rf"(?<![\w.,]){re.escape(number)}(?![\w])", body)
        if match:
            positions.append(match.start())
    if not positions:
        return body[: EXCERPT_MAX_CHARS - 1].rstrip() + "…"
    start = max(0, min(positions) - _LEAD)
    end = min(len(body), start + EXCERPT_MAX_CHARS)
    start = max(0, end - EXCERPT_MAX_CHARS)
    window = body[start:end].strip()
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(body) else ""
    return f"{prefix}{window}{suffix}"
