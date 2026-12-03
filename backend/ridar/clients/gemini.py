"""Cliente do Gemini para embeddings (gemini-embedding-001, 1536 dimensões).

Esqueleto: a implementação entra junto com a ingestão.
"""


class GeminiClient:
    def __init__(self, api_key: str, model: str, dimensions: int) -> None:
        self._api_key = api_key
        self.model = model
        self.dimensions = dimensions

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError
