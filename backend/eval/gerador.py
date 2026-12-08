"""Gerador do conjunto: um trecho entra, uma pergunta com resposta esperada sai (ou null).

O modelo é o mesmo mecanismo do /ask: DeepSeek em modo JSON, com o raciocínio desligado
(DeepSeekClient). Cada chamada passa pelo orçamento da avaliação antes e grava o custo depois.
"""

import json
from dataclasses import dataclass
from typing import Protocol

from eval.amostra import MAX_CARACTERES_PROMPT, Gerado, RespostaInvalida, Trecho
from eval.orcamento import ConfigEval, Orcamento, custo_da_chamada, margem_da_chamada
from ridar.clients.deepseek import LLMReply

PROMPT_GERADOR_VERSAO = "gerador-v1-2026-12"

SYSTEM_PROMPT = """Você cria perguntas de avaliação a partir de um trecho de release de resultados \
trimestrais de uma empresa listada na B3. Responda somente em JSON.

Se o trecho tiver um fato objetivo com número, responda {"item": {...}} com:
- "pergunta": pergunta natural em português, como um investidor perguntaria, citando a empresa \
e o trimestre, por exemplo "Qual foi a receita líquida da WEG no 3T26?". Não copie frases do \
trecho. A pergunta deve ser respondível só com este trecho.
- "resposta_esperada": resposta curta com o número e a unidade exatamente como estão no trecho, \
por exemplo "R$ 10.860.809 mil". Não arredonde, não converta e não some valores.
- "tipo": "numero_tabela" se o trecho é tabela, "numero_direto" se é texto corrido. Use o \
"Tipo do trecho" informado na mensagem do usuário.

Se o trecho não tiver um fato objetivo bom para pergunta (só texto genérico, número sem \
significado claro ou dois números que podem ser confundidos), responda {"item": null}.
Não use conhecimento externo. Não faça perguntas de opinião ou de projeção."""


class ClienteJSON(Protocol):
    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply: ...


def montar_mensagens(trecho: Trecho) -> list[dict[str, str]]:
    tipo = "tabela" if trecho.kind == "table" else "texto corrido"
    cabecalho = [
        f"Empresa: {trecho.ticker}",
        f"Trimestre: {trecho.rotulo}",
        f"Página: {trecho.pagina}",
        f"Tipo do trecho: {tipo}",
    ]
    if trecho.unidade:
        cabecalho.append(f"Unidade declarada: {trecho.unidade}")
    texto = trecho.texto[:MAX_CARACTERES_PROMPT]
    usuario = "\n".join(cabecalho) + "\n\nTrecho:\n" + texto
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": usuario},
    ]


def interpretar(conteudo: str) -> Gerado | None:
    """Lê a resposta do modelo. Qualquer desvio do formato levanta RespostaInvalida."""
    try:
        data = json.loads(conteudo)
    except json.JSONDecodeError as exc:
        raise RespostaInvalida("resposta não é JSON") from exc
    if not isinstance(data, dict) or "item" not in data:
        raise RespostaInvalida("resposta sem a chave 'item'")
    item = data["item"]
    if item is None:
        return None
    if not isinstance(item, dict):
        raise RespostaInvalida("'item' deve ser um objeto ou null")
    campos = [item.get("pergunta"), item.get("resposta_esperada"), item.get("tipo")]
    if not all(isinstance(v, str) and v.strip() for v in campos):
        raise RespostaInvalida("item sem pergunta, resposta_esperada ou tipo")
    pergunta, resposta, tipo = (str(v).strip() for v in campos)
    if tipo not in ("numero_direto", "numero_tabela"):
        raise RespostaInvalida(f"tipo desconhecido: {tipo}")
    return Gerado(pergunta=pergunta, resposta_esperada=resposta, tipo=tipo)


@dataclass
class Gerador:
    cliente: ClienteJSON
    orcamento: Orcamento
    config: ConfigEval

    def gerar(self, trecho: Trecho) -> Gerado | None:
        """Antes da chamada, confere o orçamento. O custo é gravado antes de ler a resposta."""
        mensagens = montar_mensagens(trecho)
        self.orcamento.verificar(margem_da_chamada(self.config.precos, mensagens))
        reply = self.cliente.complete_json(mensagens)
        self.orcamento.registrar(
            self.config.modelo,
            reply.input_tokens,
            reply.cache_hit_tokens,
            reply.output_tokens,
            custo_da_chamada(
                self.config, reply.input_tokens, reply.cache_hit_tokens, reply.output_tokens
            ),
        )
        return interpretar(reply.content)
