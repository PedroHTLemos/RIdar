import json
from pathlib import Path
from typing import Any

import pytest

from eval import rodar
from eval.orcamento import Orcamento, OrcamentoEsgotado
from eval.relatorio import agregar, lista_de_erros, markdown
from ridar.clients.deepseek import LLMReply
from ridar.rag.budget import Prices
from ridar.rag.service import AskOutcome


class EmbedderFalso:
    def __init__(self) -> None:
        self.chamadas = 0

    def embed_query(self, text: str) -> list[float]:
        self.chamadas += 1
        return [0.1, 0.2]


def test_cache_de_embedding_evita_nova_chamada(tmp_path: Path) -> None:
    arquivo = tmp_path / ".cache" / "embeddings.json"
    emb = EmbedderFalso()
    cache = rodar.CacheEmbeddings(emb, arquivo, "gemini@1536")
    assert cache.embed_query("pergunta") == [0.1, 0.2]
    assert cache.embed_query("pergunta") == [0.1, 0.2]
    assert emb.chamadas == 1
    novo = rodar.CacheEmbeddings(emb, arquivo, "gemini@1536")
    novo.embed_query("pergunta")
    assert emb.chamadas == 1
    assert "pergunta" not in arquivo.read_text(encoding="utf-8")  # só o hash fica no disco


class ClienteFalso:
    def __init__(self, reply: LLMReply) -> None:
        self.reply = reply

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        return self.reply


def _medido(tmp_path: Path, teto: float, margem: float) -> rodar.Medido:
    orcamento = Orcamento(teto, tmp_path / ".gastos.json")
    reply = LLMReply(content="{}", input_tokens=1000, output_tokens=100, cache_hit_tokens=0)
    return rodar.Medido(
        cliente=ClienteFalso(reply),  # type: ignore[arg-type]
        orcamento=orcamento,
        model="deepseek-v4-pro",
        precos=Prices(input_per_m=1.32, cached_per_m=0.044, output_per_m=3.96),
        margem=margem,
    )


def test_medido_registra_custo_no_orcamento_da_avaliacao(tmp_path: Path) -> None:
    medido = _medido(tmp_path, teto=1.0, margem=0.001)
    medido.complete_json([{"role": "user", "content": "x"}])
    esperado = (1000 * 1.32 + 100 * 3.96) / 1_000_000
    assert medido.custo_total == pytest.approx(esperado)
    assert medido.orcamento.gasto_usd() == pytest.approx(esperado)


def test_medido_para_antes_do_teto_sem_chamar_o_modelo(tmp_path: Path) -> None:
    medido = _medido(tmp_path, teto=0.0001, margem=0.001)
    with pytest.raises(OrcamentoEsgotado):
        medido.complete_json([])
    assert medido.custo_total == 0.0


def test_rodar_nao_grava_em_ask_logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[dict[str, Any]] = []

    def ask_falso(question: str, **kwargs: Any) -> AskOutcome:
        chamadas.append({"question": question, **kwargs})
        return AskOutcome(
            answer=None, refused=True, refusal_reason="company_not_in_base", citations=[]
        )

    monkeypatch.setattr(rodar, "ask", ask_falso)
    item = {
        "id": "re01",
        "tipo": "recusa_empresa",
        "pergunta": "Qual a receita da Natura?",
        "deve_recusar": True,
        "motivo_recusa_esperado": "company_not_in_base",
        "ticker": None,
        "trimestre": "3T26",
        "pagina": None,
        "chunk_id": None,
        "resposta_esperada": None,
        "resposta_esperada_pdf": None,
        "escala_no_trecho": None,
    }
    ctx = rodar.Contexto(
        engine=object(),
        embedder=object(),  # type: ignore[arg-type]
        flash=_medido(tmp_path, 1.0, 0.0),
        juiz=None,
        embedding_model="m@1536",
        top_k=8,
        top_k_lado=8,
        limiar=0.68,
    )
    registro = rodar.executar_item(item, ctx)
    assert chamadas[0]["log_to_db"] is False
    assert registro["recusou"] is True and registro["motivo_obtido"] == "company_not_in_base"


def test_registro_de_resposta_entra_no_agregado_e_no_relatorio() -> None:
    registro = {
        "id": "nd01",
        "tipo": "numero_direto",
        "deve_recusar": False,
        "motivo_esperado": None,
        "recusou": False,
        "motivo_obtido": None,
        "resposta": "desvalorização de 10,9%",
        "resposta_curta": "desvalorização de 10,9%",
        "citacoes": [],
        "recuperados": [],
        "hit_estrito": True,
        "hit_pagina": True,
        "posicao": 1,
        "numero": {
            "motivo": "bate",
            "valor_certo": True,
            "escala_certa": True,
            "sinal_certo": True,
            "por_juiz": False,
        },
        "citacao_correta": True,
        "fidelidade": {"fiel": True, "sem_suporte": []},
        "escala_no_trecho": True,
        "tokens": {"entrada": 1, "cache": 0, "saida": 1},
        "custo_flash": 0.001,
        "custo_juiz": 0.0005,
        "latencia": {"embed": 1, "search": 1, "llm": 1, "total": 3},
        "palavras": 4,
        "erros_juiz": [],
    }
    agg = agregar([registro])
    assert agg["hit_estrito"]["acertos"] == 1
    assert agg["numero"]["valor_certo"] == 1
    assert agg["custo"]["flash_por_item_usd"] == pytest.approx(0.001)
    assert lista_de_erros([registro]) == []
    cab = {
        k: "x"
        for k in (
            "tag",
            "data",
            "commit",
            "limiar",
            "top_k",
            "prompt_version",
            "juiz_version",
            "modelo_flash",
            "modelo_juiz",
            "modelo_embedding",
            "conjunto_sha256",
            "itens",
        )
    }
    cab["tag"] = "teste"
    texto = markdown(cab, agg, [])
    assert "# Avaliação: teste" in texto and "nenhum erro" in texto
    assert "sk-" not in texto


def test_reavaliar_recalcula_numero_sem_flash_e_mantem_o_resto(tmp_path: Path) -> None:

    conjunto = tmp_path / "conjunto.yaml"
    conjunto.write_text(
        "itens:\n"
        "- id: nt07\n  resposta_esperada: '(16.728)'\n"
        "  resposta_esperada_pdf: 'R$ (16.728) milhões'\n"
        "- id: rt01\n  resposta_esperada: null\n  resposta_esperada_pdf: null\n",
        encoding="utf-8",
    )
    import yaml

    from eval.conjunto import sha_dos_40

    sha40 = sha_dos_40(yaml.safe_load(conjunto.read_text(encoding="utf-8"))["itens"])
    resultado = tmp_path / "2026-12-08-x-teste.json"
    resultado.write_text(
        json.dumps(
            {
                "cabecalho": {
                    "tag": "teste",
                    "data": "2026-12-08",
                    "commit": "x",
                    "limiar": 0.68,
                    "top_k": 8,
                    "prompt_version": "p",
                    "juiz_version": "j",
                    "modelo_flash": "f",
                    "modelo_juiz": "m",
                    "modelo_embedding": "e",
                    "conjunto_40_sha256": sha40,
                    "conjunto_sha256": "arquivo-do-teste",
                    "itens": 2,
                },
                "itens": [
                    {
                        "id": "nt07",
                        "tipo": "numero_tabela",
                        "pergunta": "qual o total de despesas?",
                        "deve_recusar": False,
                        "motivo_esperado": None,
                        "recusou": False,
                        "motivo_obtido": None,
                        "resposta": "R$ 16.728 milhões [1].",
                        "resposta_curta": "",
                        "citacoes": [],
                        "recuperados": [],
                        "hit_estrito": True,
                        "hit_pagina": True,
                        "posicao": 1,
                        "numero": {
                            "motivo": "bate",
                            "valor_certo": True,
                            "escala_certa": True,
                            "sinal_certo": False,
                            "por_juiz": False,
                        },
                        "citacao_correta": True,
                        "fidelidade": {"fiel": True, "sem_suporte": []},
                        "escala_no_trecho": True,
                        "tokens": {"entrada": 1, "cache": 0, "saida": 1},
                        "custo_flash": 0.001,
                        "custo_juiz": 0.0,
                        "latencia": {"embed": 1, "search": 1, "llm": 1, "total": 3},
                        "palavras": 5,
                        "erros_juiz": [],
                    },
                    {
                        "id": "rt01",
                        "tipo": "recusa_trimestre",
                        "pergunta": "x",
                        "deve_recusar": True,
                        "motivo_esperado": "quarter_not_in_base",
                        "recusou": True,
                        "motivo_obtido": "quarter_not_in_base",
                        "resposta": "",
                        "resposta_curta": "",
                        "citacoes": [],
                        "recuperados": [],
                        "hit_estrito": False,
                        "hit_pagina": False,
                        "posicao": None,
                        "numero": None,
                        "citacao_correta": None,
                        "fidelidade": None,
                        "escala_no_trecho": None,
                        "tokens": {"entrada": 0, "cache": 0, "saida": 0},
                        "custo_flash": 0.0,
                        "custo_juiz": 0.0,
                        "latencia": {"embed": 0, "search": 0, "llm": 0, "total": 1},
                        "palavras": 0,
                        "erros_juiz": [],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cab = rodar.reavaliar(resultado, juiz=None, conjunto=conjunto)
    assert cab["medidor_version"] == rodar.MEDIDOR_VERSION
    dados = json.loads(resultado.read_text(encoding="utf-8"))
    nt07, rt01 = dados["itens"]
    assert nt07["numero"]["sinal_certo"] is True  # despesa entre parênteses, resposta positiva
    assert rt01["numero"] is None and rt01["recusou"] is True
    assert dados["agregado"]["numero"]["sinal_certo"] == 1
    assert resultado.with_suffix(".md").exists()


def test_juiz_recebe_o_trecho_completo_com_cabecalho(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ridar.rag.query import Quarter
    from ridar.rag.search import Hit
    from ridar.rag.service import Citation

    conteudo = "Seção: Investimentos | Unidade: US$ milhões (declarada na tabela) | Gás: 105"
    hit = Hit(
        chunk_id=728,
        ticker="PETR4",
        fiscal_year=2026,
        fiscal_quarter=3,
        page=9,
        kind="table",
        content=conteudo,
        source_url=None,
        similarity=0.8,
    )
    cit = Citation(
        n=1,
        ticker="PETR4",
        quarter=Quarter(2026, 3).label,
        page=9,
        excerpt="recorte",
        source_url="https://exemplo.invalid/release.pdf",
    )

    def ask_falso(question: str, **kwargs: Any) -> AskOutcome:
        return AskOutcome(
            answer="A tabela traz US$ 105 milhões [1].",
            refused=False,
            refusal_reason=None,
            citations=[cit],
            hits=[hit],
        )

    monkeypatch.setattr(rodar, "ask", ask_falso)
    enviados: list[str] = []

    class Juiz(ClienteFalso):
        def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
            enviados.append(" ".join(m["content"] for m in messages))
            return LLMReply(
                content='{"fiel": true, "afirmacoes_sem_suporte": []}',
                input_tokens=1,
                output_tokens=1,
                cache_hit_tokens=0,
            )

    item = {
        "id": "nd16",
        "tipo": "numero_direto",
        "pergunta": "Qual o investimento?",
        "deve_recusar": False,
        "motivo_recusa_esperado": None,
        "ticker": "PETR4",
        "trimestre": "3T26",
        "pagina": 9,
        "chunk_id": 728,
        "resposta_esperada": "US$ 105 milhões",
        "resposta_esperada_pdf": None,
        "escala_no_trecho": True,
    }
    juiz = rodar.Medido(
        cliente=Juiz(LLMReply("", 0, 0, 0)),  # type: ignore[arg-type]
        orcamento=Orcamento(1.0, tmp_path / ".gastos.json"),
        model="deepseek-v4-pro",
        precos=Prices(input_per_m=1.32, cached_per_m=0.044, output_per_m=3.96),
        margem=0.0,
    )
    ctx = rodar.Contexto(
        engine=object(),
        embedder=object(),  # type: ignore[arg-type]
        flash=_medido(tmp_path, 1.0, 0.0),
        juiz=juiz,
        embedding_model="m@1536",
        top_k=8,
        top_k_lado=8,
        limiar=0.68,
    )
    registro = rodar.executar_item(item, ctx)
    assert registro["fidelidade"] == {"fiel": True, "sem_suporte": []}
    assert any("Unidade: US$ milhões (declarada na tabela)" in e for e in enviados)
    assert all("recorte" not in e for e in enviados), "o juiz não deve receber o excerto cortado"
