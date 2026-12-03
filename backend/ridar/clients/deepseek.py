"""Cliente do DeepSeek para geração, pela API compatível com OpenAI.

Esqueleto: a implementação entra junto com o pipeline RAG.
"""


class DeepSeekClient:
    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self._api_key = api_key
        self.base_url = base_url
        self.model = model

    def generate(self, system: str, user: str) -> str:
        raise NotImplementedError
