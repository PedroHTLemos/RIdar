import pytest

from eval.amostra import (
    FaltaTrechos,
    Gerado,
    Trecho,
    executar_sorteio,
    janela,
    montar_pools,
    numero_no_trecho,
    ordenar_estratificado,
    trecho_elegivel,
)
from ridar.rag.query import Quarter

TEXTO = (
    "A receita líquida somou R$ 10.860.809 mil no trimestre, alta de 12% frente ao ano anterior. "
    * 3
)


def _trecho(
    chunk_id: int,
    ticker: str = "WEGE3",
    trimestre: int = 2,
    kind: str = "text",
    texto: str = TEXTO,
) -> Trecho:
    return Trecho(
        chunk_id=chunk_id,
        ticker=ticker,
        quarter=Quarter(2026, trimestre),
        pagina=3,
        kind=kind,
        unidade=None,
        texto=texto,
    )


def test_filtro_descarta_curto_e_sem_numero() -> None:
    assert trecho_elegivel(TEXTO)
    assert not trecho_elegivel("Texto curto com 2026.")
    assert not trecho_elegivel("x" * 300)


def test_mesma_semente_mesma_ordem_e_semente_diferente_muda() -> None:
    trechos = [_trecho(i, trimestre=2 if i % 2 else 3) for i in range(1, 41)]
    a = ordenar_estratificado(trechos, seed=42)
    assert a == ordenar_estratificado(trechos, seed=42)
    assert [t.chunk_id for t in a] != [t.chunk_id for t in ordenar_estratificado(trechos, 7)]


def test_estratificacao_intercala_trimestres() -> None:
    trechos = [_trecho(i, trimestre=2 if i <= 10 else 3) for i in range(1, 21)]
    ordem = ordenar_estratificado(trechos, seed=42)
    primeiros = [t.rotulo for t in ordem[:6]]
    assert primeiros.count("2T26") == 3 and primeiros.count("3T26") == 3
    assert {t.chunk_id for t in ordem} == set(range(1, 21))


def test_pools_separam_tipo_por_kind() -> None:
    trechos = [
        _trecho(1, kind="text"),
        _trecho(2, kind="table"),
        _trecho(3, ticker="MGLU3", kind="table"),
    ]
    quotas = {"numero_direto": {"WEGE3": 1}, "numero_tabela": {"WEGE3": 1, "MGLU3": 1}}
    pools = montar_pools(trechos, seed=42, quotas=quotas)
    assert [t.chunk_id for t in pools[("numero_direto", "WEGE3")]] == [1]
    assert [t.chunk_id for t in pools[("numero_tabela", "WEGE3")]] == [2]
    assert [t.chunk_id for t in pools[("numero_tabela", "MGLU3")]] == [3]


def test_numero_precisa_estar_no_trecho() -> None:
    assert numero_no_trecho("R$ 10.860.809 mil", TEXTO)
    assert not numero_no_trecho("R$ 9.000.000 mil", TEXTO)
    assert not numero_no_trecho("sem número", TEXTO)
    # "1" não pode casar com dígito de outro número, como 10.860.809 ou 12%.
    assert not numero_no_trecho("R$ 1 mil", TEXTO)
    assert numero_no_trecho("12%", TEXTO)


def test_janela_centra_no_numero_e_limita() -> None:
    longo = "a" * 1000 + " R$ 10.860.809 mil " + "b" * 1000
    recorte = janela(longo, "R$ 10.860.809 mil", limite=400)
    assert len(recorte) <= 402
    assert "10.860.809" in recorte
    assert janela("curto", "1", limite=400) == "curto"


def test_sorteio_descarta_null_tipo_errado_e_numero_ausente() -> None:
    trechos = [_trecho(i) for i in range(1, 6)]
    quotas = {"numero_direto": {"WEGE3": 2}}
    pools = montar_pools(trechos, seed=42, quotas=quotas)
    respostas = iter(
        [
            None,  # null
            Gerado("Pergunta?", "R$ 10.860.809 mil", "numero_tabela"),  # tipo errado
            Gerado("Pergunta?", "R$ 1 mil", "numero_direto"),  # número não está no trecho
            Gerado("Pergunta A?", "R$ 10.860.809 mil", "numero_direto"),
            Gerado("Pergunta B?", "R$ 10.860.809 mil", "numero_direto"),
        ]
    )
    aceitos, descartes = executar_sorteio(pools, lambda _t: next(respostas), quotas)
    assert [a.gerado.pergunta for a in aceitos] == ["Pergunta A?", "Pergunta B?"]
    assert descartes == 3


def test_sorteio_para_quando_faltam_trechos() -> None:
    quotas = {"numero_direto": {"WEGE3": 2}}
    pools = montar_pools([_trecho(1)], seed=42, quotas=quotas)
    with pytest.raises(FaltaTrechos):
        executar_sorteio(pools, lambda _t: None, quotas)
