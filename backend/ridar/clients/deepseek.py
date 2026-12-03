"""Cliente do DeepSeek para geração de respostas em JSON (API compatível com a da OpenAI).

O raciocínio (thinking) fica desligado: a resposta é só o JSON pedido, sem tokens de cadeia
de pensamento. A chave nunca é impressa ou gravada.
"""

from dataclasses import dataclass
from typing import Any, cast

from openai import OpenAI

MAX_OUTPUT_TOKENS = 1024


@dataclass(frozen=True)
class LLMReply:
    content: str
    input_tokens: int
    output_tokens: int
    cache_hit_tokens: int


class DeepSeekClient:
    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self._client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        response = self._client.chat.completions.create(
            model=self.model,
            messages=cast(Any, messages),
            response_format={"type": "json_object"},
            temperature=0,
            max_tokens=MAX_OUTPUT_TOKENS,
            # Documentação DeepSeek (thinking mode): desliga o raciocínio do modelo.
            extra_body={"thinking": {"type": "disabled"}},
        )
        usage = response.usage
        if usage is None:
            raise ValueError("a API do DeepSeek não devolveu o uso de tokens")
        cache_hit = getattr(usage, "prompt_cache_hit_tokens", 0) or 0
        return LLMReply(
            content=response.choices[0].message.content or "",
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            cache_hit_tokens=int(cache_hit),
        )
