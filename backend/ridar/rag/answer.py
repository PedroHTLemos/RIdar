"""Validação da resposta do modelo: citações inválidas saem, e resposta sem fonte vira recusa."""

import json
import re
from dataclasses import dataclass

from ridar.rag.query import RefusalReason

_INLINE_CITATION_RE = re.compile(r"\[(\d+)\]")
_SPACED_CITATION_RE = re.compile(r"\s*\[(\d+)\]")
_NUMBER_RE = re.compile(r"\d")
_MODEL_REASONS: frozenset[str] = frozenset({"no_relevant_context", "out_of_scope"})


class ModelOutputError(ValueError):
    """A resposta do modelo não é o JSON esperado."""


@dataclass(frozen=True)
class ModelReply:
    answer: str | None
    refused: bool
    reason: str | None
    cited: list[int]


@dataclass(frozen=True)
class Verdict:
    answer: str | None
    refused: bool
    refusal_reason: RefusalReason | None
    cited: list[int]


def parse_model_reply(content: str) -> ModelReply:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ModelOutputError("resposta do modelo não é JSON") from exc
    if not isinstance(data, dict):
        raise ModelOutputError("resposta do modelo não é um objeto JSON")
    answer = data.get("answer")
    cited = data.get("cited") or []
    if not isinstance(cited, list) or not all(isinstance(n, int) for n in cited):
        raise ModelOutputError("campo cited deve ser uma lista de inteiros")
    return ModelReply(
        answer=answer if isinstance(answer, str) and answer.strip() else None,
        refused=bool(data.get("refused", False)),
        reason=data.get("reason") if isinstance(data.get("reason"), str) else None,
        cited=list(cited),
    )


def validate(reply: ModelReply, excerpt_numbers: set[int]) -> Verdict:
    """Aplica as regras de validação sobre a resposta do modelo.

    - Citações com número que não existe nos trechos são descartadas, inclusive no texto.
    - Resposta com número e nenhuma citação válida vira recusa "no_relevant_context".
    - Recusa do modelo mantém o motivo, se for um motivo conhecido.
    """
    if reply.refused or reply.answer is None or not reply.answer.strip():
        reason: RefusalReason = (
            reply.reason  # type: ignore[assignment]
            if reply.reason in _MODEL_REASONS
            else "no_relevant_context"
        )
        return Verdict(reply.answer, True, reason, [])

    inline = {int(n) for n in _INLINE_CITATION_RE.findall(reply.answer)}
    valid = sorted(n for n in {*reply.cited, *inline} if n in excerpt_numbers)
    text = _SPACED_CITATION_RE.sub(
        lambda m: m[0] if int(m[1]) in excerpt_numbers else "", reply.answer
    ).strip()
    if _NUMBER_RE.search(text) and not valid:
        return Verdict(None, True, "no_relevant_context", [])
    return Verdict(text, False, None, valid)
