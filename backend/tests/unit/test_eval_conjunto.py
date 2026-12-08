from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy.engine import make_url

from eval import gerar_conjunto
from eval.amostra import Gerado, Sorteado, Trecho, escala_no_trecho
from eval.conjunto import CAMPOS, escrever, item_de_recusa, item_de_sorteado, validar
from eval.gerar_conjunto import garantir_banco_local, main, numerar
from eval.orcamento import Orcamento
from eval.recusas import RECUSAS, Recusa, verificar
from ridar.clients.deepseek import LLMReply
from ridar.rag.query import CompanyRef, KnowledgeBase, Quarter

EMPRESAS = [
    CompanyRef("ITUB4", "Itaú Unibanco Holding S.A."),
    CompanyRef("MGLU3", "Magazine Luiza S.A."),
    CompanyRef("PETR4", "Petróleo Brasileiro S.A. - Petrobras"),
    CompanyRef("WEGE3", "WEG S.A."),
]
BASE = KnowledgeBase(
    quarters={e.ticker: frozenset({Quarter(2026, 2), Quarter(2026, 3)}) for e in EMPRESAS}
)
TEXTO_LIMPO = "Resultado do trimestre com receita de R$ 1.234 mil e margem de 10%. " * 4


def _sorteado(tipo: str = "numero_direto") -> Sorteado:
    trecho = Trecho(
        chunk_id=5,
        ticker="WEGE3",
        quarter=Quarter(2026, 3),
        pagina=9,
        kind="text",
        unidade=None,
        texto=TEXTO_LIMPO,
    )
    gerado = Gerado("Qual foi a receita da WEG no 3T26?", "R$ 1.234 mil", tipo)
    return Sorteado(tipo, trecho, gerado)


def test_item_de_sorteado_tem_esquema_e_nao_vem_revisado() -> None:
    item = item_de_sorteado(_sorteado(), 1)
    assert tuple(item.keys()) == CAMPOS
    assert item["id"] == "nd01"
    assert item["revisado"] is False and item["nota_revisao"] == ""
    assert item["deve_recusar"] is False
    assert item["trecho_origem"] is not None and len(item["trecho_origem"]) <= 400
    assert validar([item]) == []


def test_recusa_tem_resposta_nula_e_motivo() -> None:
    item = item_de_recusa(RECUSAS[0])
    assert item["resposta_esperada"] is None
    assert item["deve_recusar"] is True
    assert item["motivo_recusa_esperado"] == "quarter_not_in_base"
    assert validar([item]) == []


def test_validar_aceita_revisado_booleano_e_pega_recusa_com_resposta() -> None:
    item = item_de_sorteado(_sorteado(), 1)
    item["revisado"] = True
    assert validar([item]) == []
    item["revisado"] = "sim"
    assert any("revisado deve ser" in e for e in validar([item]))
    recusa = item_de_recusa(RECUSAS[0])
    recusa["resposta_esperada"] = "algo"
    assert any("recusa com resposta" in e for e in validar([recusa]))


def test_ids_repetidos_sao_erro() -> None:
    item = item_de_sorteado(_sorteado(), 1)
    assert any("repetidos" in e for e in validar([item, dict(item)]))


def test_numerar_separa_por_tipo() -> None:
    itens = numerar([_sorteado("numero_direto"), _sorteado("numero_tabela")])
    assert [i["id"] for i in itens] == ["nd01", "nt01"]


def test_escrever_gera_yaml_que_volta_igual(tmp_path: Path) -> None:
    caminho = tmp_path / "conjunto.yaml"
    itens = [item_de_sorteado(_sorteado(), 1)] + [item_de_recusa(r) for r in RECUSAS]
    escrever(itens, caminho)
    lido = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    assert lido["itens"] == itens
    assert "R$ 1.234 mil" in caminho.read_text(encoding="utf-8")


def test_escrever_recusa_conjunto_invalido(tmp_path: Path) -> None:
    item = item_de_sorteado(_sorteado(), 1)
    item["revisado"] = "sim"
    with pytest.raises(ValueError, match="inválido"):
        escrever([item], tmp_path / "x.yaml")
    assert not (tmp_path / "x.yaml").exists()


def test_recusas_do_conjunto_passam_na_verificacao() -> None:
    textos = {e.ticker: [TEXTO_LIMPO] for e in EMPRESAS}
    assert verificar(RECUSAS, BASE, EMPRESAS, textos) == []


def test_verificacao_pega_termo_que_existe_na_base() -> None:
    textos = {e.ticker: [TEXTO_LIMPO] for e in EMPRESAS}
    textos["ITUB4"] = ["O EBITDA ajustado do trimestre foi de R$ 9 mil."]
    erros = verificar(RECUSAS, BASE, EMPRESAS, textos)
    assert any(e.startswith("rm01") for e in erros)


def test_verificacao_pega_trimestre_que_esta_na_base() -> None:
    kb = KnowledgeBase(quarters={"MGLU3": frozenset({Quarter(2020, 1)})})
    erros = verificar((RECUSAS[0],), kb, EMPRESAS, {})
    assert erros and erros[0].startswith("rt01")


def test_verificacao_pega_empresa_da_base_e_opiniao_que_nao_e_filtrada() -> None:
    erro_empresa = Recusa("re", "recusa_empresa", "Qual a receita da WEG?", "company_not_in_base")
    erro_opiniao = Recusa("ro", "recusa_opiniao", "Qual a receita da WEG?", "out_of_scope")
    erros = verificar((erro_empresa, erro_opiniao), BASE, EMPRESAS, {})
    assert any("empresa da base" in e for e in erros)
    assert any("opinião" in e for e in erros)


def test_geracao_so_roda_no_banco_local() -> None:
    garantir_banco_local(make_url("postgresql+psycopg://u:p@localhost:5433/ridar"))
    with pytest.raises(SystemExit, match="recusado"):
        garantir_banco_local(make_url("postgresql+psycopg://u:p@ep-algo.neon.tech:5432/ridar"))
    with pytest.raises(SystemExit, match="recusado"):
        garantir_banco_local(make_url("postgresql+psycopg://u:p@localhost:5432/ridar"))


class _Conexao:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *args: object) -> None:
        return None


class _EngineFalso:
    url = make_url("postgresql+psycopg://u:p@localhost:5433/ridar")

    def connect(self) -> _Conexao:
        return _Conexao()


class _ClienteFalso:
    """Responde um item para cada trecho, com o tipo que o trecho pede."""

    def __init__(self, **_: Any) -> None:
        pass

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        usuario = messages[1]["content"]
        tipo = "numero_tabela" if "Tipo do trecho: tabela" in usuario else "numero_direto"
        conteudo = (
            f'{{"item": {{"pergunta": "Qual foi a receita?", '
            f'"resposta_esperada": "R$ 1.234 mil", "tipo": "{tipo}"}}}}'
        )
        return LLMReply(content=conteudo, input_tokens=800, output_tokens=40, cache_hit_tokens=0)


def _trechos_falsos() -> list[Trecho]:
    trechos: list[Trecho] = []
    chunk = 1
    for empresa in EMPRESAS:
        for trimestre in (2, 3):
            for kind in ("text", "table"):
                for n in range(12):
                    texto = f"{TEXTO_LIMPO} Item {n} da empresa {empresa.ticker}."
                    trechos.append(
                        Trecho(
                            chunk,
                            empresa.ticker,
                            Quarter(2026, trimestre),
                            n + 1,
                            kind,
                            "R$ mil" if kind == "table" else None,
                            texto,
                        )
                    )
                    chunk += 1
    return trechos


def test_main_ponta_a_ponta_com_banco_e_deepseek_falsos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gastos = tmp_path / ".gastos.json"
    monkeypatch.setattr(gerar_conjunto, "get_engine", lambda: _EngineFalso())
    monkeypatch.setattr(gerar_conjunto, "carregar_trechos", lambda _c: _trechos_falsos())
    monkeypatch.setattr(
        gerar_conjunto,
        "carregar_base",
        lambda _c: (BASE, EMPRESAS, {e.ticker: [TEXTO_LIMPO] for e in EMPRESAS}),
    )
    monkeypatch.setattr(gerar_conjunto, "DeepSeekClient", _ClienteFalso)
    monkeypatch.setattr(gerar_conjunto, "Orcamento", lambda teto: Orcamento(teto, gastos))
    saida = tmp_path / "conjunto.yaml"

    assert main(["--saida", str(saida)]) == 0

    itens = yaml.safe_load(saida.read_text(encoding="utf-8"))["itens"]
    perguntas = [i for i in itens if not i["deve_recusar"]]
    recusas = [i for i in itens if i["deve_recusar"]]
    assert len(perguntas) == 27
    assert sum(i["tipo"] == "numero_direto" for i in perguntas) == 18
    assert sum(i["tipo"] == "numero_tabela" for i in perguntas) == 9
    assert len(recusas) == 14
    assert all(i["revisado"] is False for i in itens)
    assert gastos.exists()  # o gasto foi registrado no arquivo da avaliação, não na demo
    assert Orcamento(1.0, gastos).gasto_usd() > 0


def test_main_para_no_teto_sem_gravar_saida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gerar_conjunto, "get_engine", lambda: _EngineFalso())
    monkeypatch.setattr(gerar_conjunto, "carregar_trechos", lambda _c: _trechos_falsos())
    monkeypatch.setattr(
        gerar_conjunto,
        "carregar_base",
        lambda _c: (BASE, EMPRESAS, {e.ticker: [TEXTO_LIMPO] for e in EMPRESAS}),
    )
    monkeypatch.setattr(gerar_conjunto, "DeepSeekClient", _ClienteFalso)
    monkeypatch.setattr(
        gerar_conjunto, "Orcamento", lambda teto: Orcamento(0.0001, tmp_path / ".gastos.json")
    )
    saida = tmp_path / "conjunto.yaml"

    assert main(["--saida", str(saida)]) == 2
    assert not saida.exists()


def test_escala_no_trecho_olha_unidade_do_chunk_ou_a_propria_resposta() -> None:
    assert escala_no_trecho("(16.728)", "R$ milhões") is True
    assert escala_no_trecho("8.943,6", None) is False
    assert escala_no_trecho("R$ 10,4 bilhões", None) is True
    assert escala_no_trecho("5,4%", None) is True


def test_validar_exige_escala_booleana_e_pdf_nao_vazio() -> None:
    item = item_de_sorteado(_sorteado(), 1)
    item["escala_no_trecho"] = None
    assert any("escala_no_trecho" in e for e in validar([item]))
    item = item_de_sorteado(_sorteado(), 1)
    item["resposta_esperada_pdf"] = "  "
    assert any("resposta_esperada_pdf" in e for e in validar([item]))


def test_recusa_nao_tem_escala_nem_pdf() -> None:
    recusa = item_de_recusa(RECUSAS[0])
    assert recusa["escala_no_trecho"] is None and recusa["resposta_esperada_pdf"] is None
    assert validar([recusa]) == []
    recusa["escala_no_trecho"] = True
    assert any("recusa com escala" in e for e in validar([recusa]))
