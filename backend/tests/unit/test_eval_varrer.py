from typing import Any

import pytest

from eval import varrer
from eval.varrer import (
    KS,
    LIMIARES,
    Caso,
    EmbeddingAusente,
    Origem,
    SemEmbedding,
    Trecho,
    _SemEmbedder,
    acerto_no_k,
    avaliar,
    coletar,
    distribuicao,
    grade,
    markdown,
    tabela,
)
from ridar.rag.query import KnowledgeBase, Quarter
from ridar.rag.search import Hit


def trecho(chunk: int, sim: float, pagina: int = 1, caracteres: int = 400) -> Trecho:
    return Trecho(
        chunk_id=chunk,
        ticker="WEGE3",
        trimestre="2T26",
        pagina=pagina,
        similaridade=sim,
        caracteres=caracteres,
    )


def caso_resposta(origem_chunk: int, posicao: int, top1: float = 0.9) -> Caso:
    """12 trechos com similaridade decrescente; o de origem fica na posição pedida."""
    trechos = []
    for i in range(1, 13):
        chunk = origem_chunk if i == posicao else 1000 + i
        trechos.append(trecho(chunk, top1 - 0.01 * (i - 1), pagina=i))
    return Caso(
        id=f"c{origem_chunk}",
        tipo="numero_direto",
        deve_recusar=False,
        recusa_antecipada=None,
        origem=Origem(origem_chunk, "WEGE3", "2T26", posicao),
        trechos=tuple(trechos),
    )


def caso_recusa(id_: str, top1: float) -> Caso:
    return Caso(
        id=id_,
        tipo="recusa_metrica",
        deve_recusar=True,
        recusa_antecipada=None,
        origem=Origem(None, None, None, None),
        trechos=(trecho(1, top1),),
    )


def test_prefixo_de_k_usa_o_mesmo_resultado() -> None:
    c = caso_resposta(origem_chunk=77, posicao=6)
    assert acerto_no_k(c, 4).estrito is False
    assert acerto_no_k(c, 6).estrito is True
    assert acerto_no_k(c, 8).posicao == 6
    assert len(c.trechos[:4]) == 4


def test_origem_fora_dos_12_nao_acerta_em_nenhum_k() -> None:
    c = caso_resposta(origem_chunk=77, posicao=13)  # origem não entra nos 12 trechos
    assert all(acerto_no_k(c, k).estrito is False for k in KS)


def test_recusa_por_limiar_separa_indevida_de_correta() -> None:
    responder = caso_resposta(origem_chunk=77, posicao=1, top1=0.65)
    recusar = caso_recusa("r1", top1=0.65)
    casos = [responder, recusar]

    em_068 = avaliar(casos, 0.68, 8)
    assert em_068["recusas_indevidas"] == ["c77"]
    assert em_068["recusas_corretas"] == ["r1"]

    em_060 = avaliar(casos, 0.60, 8)
    assert em_060["recusas_indevidas"] == []
    assert em_060["recusas_corretas"] == []


def test_recusa_antecipada_nao_conta_como_recusa_por_limiar() -> None:
    antecipada = Caso(
        id="rt1",
        tipo="recusa_trimestre",
        deve_recusar=True,
        recusa_antecipada="quarter_not_in_base",
        origem=Origem(None, None, None, None),
    )
    r = avaliar([antecipada], 0.68, 8)
    assert r["recusas_corretas"] == []
    assert r["chamadas_flash"] == 0
    assert r["tokens_medios_por_pergunta"] == 0.0


def test_hit_so_conta_quando_a_pergunta_chega_ao_llm() -> None:
    c = caso_resposta(origem_chunk=77, posicao=1, top1=0.65)
    assert avaliar([c], 0.68, 8)["hit_estrito"] == 0
    assert avaliar([c], 0.60, 8)["hit_estrito"] == 1


def test_tokens_estimados_somam_os_k_primeiros_trechos() -> None:
    c = Caso(
        id="c",
        tipo="numero_direto",
        deve_recusar=False,
        recusa_antecipada=None,
        origem=Origem(1, "WEGE3", "2T26", 1),
        trechos=(trecho(1, 0.9, caracteres=400), trecho(2, 0.8, caracteres=800)),
    )
    r = avaliar([c], 0.6, 2)
    assert r["tokens_medios_por_pergunta"] == 300.0  # (400 + 800) / 4
    assert r["chamadas_flash"] == 1


def test_grade_tem_todas_as_combinacoes() -> None:
    casos = [caso_resposta(77, 1), caso_recusa("r1", 0.5)]
    g = grade(casos)
    assert len(LIMIARES) == 9
    assert LIMIARES[0] == 0.60 and LIMIARES[-1] == 0.76
    assert len(g) == len(LIMIARES) * len(KS)
    assert {(e["limiar"], e["k"]) for e in g} == {(lim, k) for lim in LIMIARES for k in KS}


def test_distribuicao_separa_os_dois_grupos() -> None:
    casos = [
        caso_resposta(77, 1, top1=0.80),
        caso_resposta(78, 1, top1=0.70),
        caso_recusa("r1", top1=0.66),
        caso_recusa("r2", top1=0.62),
    ]
    d = distribuicao(casos)
    assert d["devem_responder"] == {"n": 2, "min": 0.7, "mediana": 0.75, "max": 0.8}
    assert d["devem_recusar_na_busca"] == {"n": 2, "min": 0.62, "mediana": 0.64, "max": 0.66}
    assert d["recusas_antecipadas"] == {}


def test_tabela_marca_origem_fora_do_8_e_top1_baixo() -> None:
    fora_do_8 = caso_resposta(77, posicao=10, top1=0.9)
    so_baixo = caso_resposta(78, posicao=1, top1=0.71)
    ok = caso_resposta(79, posicao=2, top1=0.9)
    linhas = {t["id"]: t for t in tabela([fora_do_8, so_baixo, ok])}
    assert set(linhas) == {"c77", "c78"}
    assert linhas["c77"]["origem_posicao"] == 10
    assert linhas["c78"]["origem_similaridade"] == pytest.approx(0.71)


def test_tabela_mostra_fora_dos_12() -> None:
    c = caso_resposta(77, posicao=13, top1=0.9)
    linha = tabela([c])[0]
    assert linha["origem_posicao"] == "fora dos 12"
    assert linha["origem_similaridade"] is None


def test_markdown_tem_cabecalho_e_grades() -> None:
    casos = [caso_resposta(77, 1), caso_recusa("r1", 0.5)]
    rel = varrer.rodar_varredura(casos, {"commit": "abc1234", "conjunto_sha256": "x"})
    md = markdown(rel)
    assert "| commit | abc1234 |" in md
    assert "hit@k estrito" in md
    assert "recusas indevidas" in md
    assert "| 0.68 |" in md


class _EmbedderFixo:
    def __init__(self, faltando: set[str]) -> None:
        self.faltando = faltando

    def embed_query(self, text: str) -> list[float]:
        if text in self.faltando:
            raise EmbeddingAusente(text)
        return [0.1, 0.2]


class _CacheFalso:
    def __init__(self, faltando: set[str]) -> None:
        self._e = _EmbedderFixo(faltando)

    def embed_query(self, text: str) -> list[float]:
        return self._e.embed_query(text)


def _item(id_: str, pergunta: str, deve_recusar: bool = False) -> dict[str, Any]:
    return {
        "id": id_,
        "tipo": "recusa_trimestre" if deve_recusar else "numero_direto",
        "pergunta": pergunta,
        "deve_recusar": deve_recusar,
        "chunk_id": None if deve_recusar else 77,
        "ticker": None if deve_recusar else "WEGE3",
        "trimestre": None if deve_recusar else "2T26",
        "pagina": None if deve_recusar else 1,
    }


def _hit(chunk: int) -> Hit:
    return Hit(
        chunk_id=chunk,
        ticker="WEGE3",
        fiscal_year=2026,
        fiscal_quarter=2,
        page=1,
        kind="text",
        content="x" * 400,
        source_url=None,
        similarity=0.9,
    )


def test_coletar_nao_pede_embedding_para_recusa_antecipada() -> None:
    conhecimento = KnowledgeBase({"WEGE3": frozenset({Quarter(2026, 2)})})
    itens = [_item("rt1", "Qual a receita da WEG no 1T20?", deve_recusar=True)]
    chamadas: list[str] = []

    def buscar(filtros: Any, vetor: list[float]) -> list[Hit]:
        chamadas.append("busca")
        return []

    casos = coletar(itens, conhecimento, [], _CacheFalso(faltando={itens[0]["pergunta"]}), buscar)
    assert casos[0].recusa_antecipada == "quarter_not_in_base"
    assert chamadas == []


def test_coletar_para_se_faltar_embedding_de_item_que_chega_a_busca() -> None:
    conhecimento = KnowledgeBase({"WEGE3": frozenset({Quarter(2026, 2)})})
    itens = [_item("nd1", "Qual a receita da WEG no 2T26?")]
    with pytest.raises(SemEmbedding) as exc:
        coletar(
            itens, conhecimento, [], _CacheFalso(faltando={itens[0]["pergunta"]}), lambda f, v: []
        )
    assert exc.value.ids == ["nd1"]


def test_coletar_usa_busca_com_k_maximo_e_grava_trechos() -> None:
    conhecimento = KnowledgeBase({"WEGE3": frozenset({Quarter(2026, 2)})})
    itens = [_item("nd1", "Qual a receita da WEG no 2T26?")]
    vistos: list[list[float]] = []

    def buscar(filtros: Any, vetor: list[float]) -> list[Hit]:
        vistos.append(vetor)
        return [_hit(77), _hit(78)]

    casos = coletar(itens, conhecimento, [], _CacheFalso(faltando=set()), buscar)
    assert vistos == [[0.1, 0.2]]
    assert casos[0].recusa_antecipada is None
    assert [t.chunk_id for t in casos[0].trechos] == [77, 78]
    assert casos[0].trechos[0].trimestre == "2T26"
    assert casos[0].trechos[0].caracteres == 400


def test_sem_embedder_novo_qualquer_pergunta_sem_cache_para() -> None:
    with pytest.raises(EmbeddingAusente):
        _SemEmbedder().embed_query("pergunta nova")
