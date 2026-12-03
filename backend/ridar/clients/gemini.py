"""Cliente do Gemini para embeddings (gemini-embedding-001, 1536 dimensões)."""

import math
from collections.abc import Sequence
from typing import cast

from google import genai
from google.genai import types

DOCUMENT_TASK_TYPE = "RETRIEVAL_DOCUMENT"
QUERY_TASK_TYPE = "RETRIEVAL_QUERY"


def l2_normalize(vector: Sequence[float]) -> list[float]:
    """Normaliza um vetor para norma 1. Vetores com todas as componentes nulas são rejeitados."""
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0.0:
        raise ValueError("embedding com norma zero")
    return [x / norm for x in vector]


class GeminiClient:
    """Envia textos em lote para a API de embeddings. A chave nunca é impressa ou gravada."""

    def __init__(self, api_key: str, model: str, dimensions: int) -> None:
        self._client = genai.Client(api_key=api_key)
        self.model = model
        self.dimensions = dimensions

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, DOCUMENT_TASK_TYPE)

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], QUERY_TASK_TYPE)[0]

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        # list[str] funciona em runtime; o alias do SDK é mais largo e listas são invariantes.
        contents = cast(types.ContentListUnion, texts)
        response = self._client.models.embed_content(
            model=self.model,
            contents=contents,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self.dimensions,
            ),
        )
        embeddings = response.embeddings or []
        if len(embeddings) != len(texts):
            raise ValueError(
                f"a API devolveu {len(embeddings)} embeddings para {len(texts)} textos"
            )
        return [l2_normalize(item.values or []) for item in embeddings]
