"""Funções puras da comparação de busca (eval/comparar_busca.py): sem banco e sem rede."""

from eval.comparar_busca import Item, ganhos, posicao_da_origem, regressoes, tokens_medios
from ridar.rag.query import QueryFilters
from ridar.rag.search import Hit


def _hit(chunk_id: int, conteudo: str = "x") -> Hit:
    return Hit(
        chunk_id=chunk_id,
        ticker="PETR4",
        fiscal_year=2026,
        fiscal_quarter=2,
        page=28,
        kind="table",
        content=conteudo,
        source_url=None,
        similarity=0.8,
    )


def _item(chunk_id: int) -> Item:
    return Item(
        id="nt08",
        pergunta="Qual foi o resultado financeiro líquido da Petrobras no 2T26?",
        filtros=QueryFilters(ticker=None, quarter=None, out_of_scope=False),
        vetor=[0.0],
        chunk_id=chunk_id,
        ticker="PETR4",
        trimestre="2T26",
        pagina=28,
    )


def test_regressao_e_item_que_acerta_na_base_e_deixa_de_acertar() -> None:
    base = {"a": True, "b": True, "c": False}
    outra = {"a": True, "b": False, "c": True}
    assert regressoes(base, outra) == ["b"]
    assert ganhos(base, outra) == ["c"]


def test_item_ausente_na_outra_conta_como_erro() -> None:
    assert regressoes({"a": True}, {}) == ["a"]


def test_sem_mudanca_nao_ha_regressao_nem_ganho() -> None:
    mesmo = {"a": True, "b": False}
    assert regressoes(mesmo, mesmo) == []
    assert ganhos(mesmo, mesmo) == []


def test_tokens_medios_usa_caracteres_dos_k_trechos_sobre_quatro() -> None:
    por_item = [[_hit(1, "x" * 400), _hit(2, "x" * 400)], [_hit(3, "x" * 800)]]
    # Item 1: 800/4 = 200 tokens; item 2: 800/4 = 200; média 200.
    assert tokens_medios(por_item, k=8) == 200.0
    # Com k=1 só o primeiro trecho conta: 100 e 200, média 150.
    assert tokens_medios(por_item, k=1) == 150.0


def test_tokens_medios_sem_itens_e_zero() -> None:
    assert tokens_medios([], k=8) == 0.0


def test_posicao_da_origem_e_none_se_nao_esta_na_lista() -> None:
    hits = [_hit(10), _hit(20), _hit(30)]
    assert posicao_da_origem(_item(20), hits) == 2
    assert posicao_da_origem(_item(99), hits) is None
