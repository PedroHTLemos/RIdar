from types import SimpleNamespace
from typing import Any

from ridar.clients.deepseek import DeepSeekClient
from ridar.clients.gemini import GeminiClient


class _FakeGeminiModels:
    def __init__(self, vectors: list[list[float]]) -> None:
        self.vectors = vectors
        self.calls: list[dict[str, Any]] = []

    def embed_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return SimpleNamespace(embeddings=[SimpleNamespace(values=v) for v in self.vectors])


def _gemini(vectors: list[list[float]]) -> tuple[GeminiClient, _FakeGeminiModels]:
    client = GeminiClient(api_key="gemini-test-value", model="gemini-embedding-001", dimensions=2)
    models = _FakeGeminiModels(vectors)
    client._client = SimpleNamespace(models=models)  # type: ignore[assignment]
    return client, models


def test_embed_query_uses_retrieval_query_and_normalizes() -> None:
    client, models = _gemini([[3.0, 4.0]])

    vector = client.embed_query("receita da WEG")

    assert vector == [0.6, 0.8]
    config = models.calls[0]["config"]
    assert config.task_type == "RETRIEVAL_QUERY"
    assert config.output_dimensionality == 2


def test_embed_documents_still_uses_retrieval_document() -> None:
    client, models = _gemini([[1.0, 0.0], [0.0, 2.0]])

    client.embed_documents(["a", "b"])

    assert models.calls[0]["config"].task_type == "RETRIEVAL_DOCUMENT"


class _FakeCompletions:
    def __init__(self, content: str) -> None:
        self.content = content
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        usage = SimpleNamespace(prompt_tokens=120, completion_tokens=30, prompt_cache_hit_tokens=64)
        message = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def test_deepseek_disables_thinking_and_asks_for_json() -> None:
    client = DeepSeekClient(api_key="deepseek-test-value", base_url="https://x", model="m")
    completions = _FakeCompletions('{"answer": null}')
    client._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))  # type: ignore[assignment]

    reply = client.complete_json([{"role": "user", "content": "json"}])

    assert completions.kwargs["extra_body"] == {"thinking": {"type": "disabled"}}
    assert completions.kwargs["response_format"] == {"type": "json_object"}
    assert completions.kwargs["temperature"] == 0
    assert (reply.input_tokens, reply.output_tokens, reply.cache_hit_tokens) == (120, 30, 64)
    assert reply.content == '{"answer": null}'
