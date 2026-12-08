import yaml

from ridar.rag.empresas import EMPRESAS_B3_PATH, nomes_b3
from ridar.rag.query import find_company_names


def test_yaml_lists_the_76_companies_with_source_and_valid_modes() -> None:
    texto = EMPRESAS_B3_PATH.read_text(encoding="utf-8")
    assert "https://sistemaswebb3-listados.b3.com.br/indexPage/day/IBOV" in texto
    assert "08/12/2026" in texto

    dados = yaml.safe_load(texto)["empresas"]
    assert len(dados) == 76
    assert {e["modo"] for e in dados} <= {"nome", "nome_no_meio", "excluido"}
    assert all(e["aliases"] for e in dados)


def test_company_names_from_the_brief_are_detected() -> None:
    nomes = nomes_b3()
    assert find_company_names("Qual o lucro da Ambev no 3T26?", nomes) == ("ABEV3",)
    assert find_company_names("Qual a receita da Natura no 3T26?", nomes) == ("NATU3",)
    assert find_company_names("Qual a receita da Vale no 3T26?", nomes) == ("VALE3",)


def test_b3_is_not_detected_by_name() -> None:
    assert "B3SA3" not in {n.ticker for n in nomes_b3()}
