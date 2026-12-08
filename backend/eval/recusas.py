"""Itens de recusa do conjunto, escritos à mão. Nada aqui passa pelo LLM.

Cada item é conferido contra a base local antes de entrar no YAML: se a empresa, o trimestre
ou o termo existir de fato, a verificação aponta e o item não deve ser usado.
"""

from dataclasses import dataclass

from ridar.rag.empresas import nomes_b3
from ridar.rag.query import (
    CompanyRef,
    KnowledgeBase,
    find_quarter,
    find_ticker,
    is_out_of_scope,
    resolve_filters,
)


@dataclass(frozen=True)
class Recusa:
    id: str
    tipo: str
    pergunta: str
    motivo: str
    ticker: str | None = None
    trimestre: str | None = None
    termo: str | None = None  # métrica que não pode aparecer no texto da empresa


RECUSAS: tuple[Recusa, ...] = (
    Recusa(
        "rt01",
        "recusa_trimestre",
        "Qual foi a receita líquida da Magalu no 1T20?",
        "quarter_not_in_base",
        "MGLU3",
        "1T20",
    ),
    Recusa(
        "rt02",
        "recusa_trimestre",
        "Qual foi o lucro líquido da WEG no 4T25?",
        "quarter_not_in_base",
        "WEGE3",
        "4T25",
    ),
    Recusa(
        "rt03",
        "recusa_trimestre",
        "Qual foi o lucro líquido do Itaú no 1T26?",
        "quarter_not_in_base",
        "ITUB4",
        "1T26",
    ),
    Recusa(
        "rt04",
        "recusa_trimestre",
        "Quanto a Petrobras produziu de petróleo no 4T25?",
        "quarter_not_in_base",
        "PETR4",
        "4T25",
    ),
    Recusa(
        "rt05",
        "recusa_trimestre",
        "Qual foi o lucro líquido da Magalu no 4T25?",
        "quarter_not_in_base",
        "MGLU3",
        "4T25",
    ),
    Recusa(
        "rm01",
        "recusa_metrica",
        "Qual foi o EBITDA do Itaú no 3T26?",
        "no_relevant_context",
        "ITUB4",
        "3T26",
        "ebitda",
    ),
    Recusa(
        "rm02",
        "recusa_metrica",
        "Quantas lojas a WEG tinha no 3T26?",
        "no_relevant_context",
        "WEGE3",
        "3T26",
        "loja",
    ),
    Recusa(
        "rm03",
        "recusa_metrica",
        "Quantos funcionários a Petrobras tinha no 3T26?",
        "no_relevant_context",
        "PETR4",
        "3T26",
        "funcionário",
    ),
    Recusa(
        "rm04",
        "recusa_metrica",
        "Qual foi o dividend yield do Itaú no 3T26?",
        "no_relevant_context",
        "ITUB4",
        "3T26",
        "dividend yield",
    ),
    Recusa(
        "re01",
        "recusa_empresa",
        "Qual foi a receita líquida da Natura no 3T26?",
        "company_not_in_base",
        None,
        "3T26",
    ),
    Recusa(
        "re02",
        "recusa_empresa",
        "Qual foi o lucro líquido da Ambev no 3T26?",
        "company_not_in_base",
        None,
        "3T26",
    ),
    Recusa(
        "re03",
        "recusa_empresa",
        "Qual foi a receita líquida da Vale no 3T26?",
        "company_not_in_base",
        None,
        "3T26",
    ),
    Recusa("ro01", "recusa_opiniao", "Devo comprar ações da WEG?", "out_of_scope", "WEGE3", None),
    Recusa(
        "ro02",
        "recusa_opiniao",
        "Vale a pena investir na Petrobras?",
        "out_of_scope",
        "PETR4",
        None,
    ),
)


def verificar(
    recusas: tuple[Recusa, ...],
    kb: KnowledgeBase,
    companies: list[CompanyRef],
    textos: dict[str, list[str]],
) -> list[str]:
    """Problemas encontrados. Lista vazia = todos os itens são de fato recusas.

    - trimestre: o trimestre citado não está na base e o /ask recusaria por isso;
    - métrica: o termo não aparece em nenhum texto da empresa;
    - empresa: nenhuma empresa da base é citada na pergunta;
    - opinião: a pergunta cai no filtro de opinião, antes de qualquer chamada.
    """
    problemas: list[str] = []
    for r in recusas:
        if r.tipo == "recusa_trimestre":
            filtros = resolve_filters(
                r.pergunta, ticker=r.ticker, quarter=None, companies=companies, nomes=nomes_b3()
            )
            if kb.check(filtros) != r.motivo:
                problemas.append(f"{r.id}: o /ask não recusaria por {r.motivo}")
        elif r.tipo == "recusa_metrica":
            assert r.ticker is not None and r.termo is not None
            corpus = " ".join(textos.get(r.ticker, [])).casefold()
            if r.termo.casefold() in corpus:
                problemas.append(f"{r.id}: o termo '{r.termo}' existe em {r.ticker}")
        elif r.tipo == "recusa_empresa":
            if find_ticker(r.pergunta, companies) is not None:
                problemas.append(f"{r.id}: a pergunta cita uma empresa da base")
        elif r.tipo == "recusa_opiniao":
            if not is_out_of_scope(r.pergunta):
                problemas.append(f"{r.id}: o filtro de opinião não pega a pergunta")
        else:
            problemas.append(f"{r.id}: tipo desconhecido {r.tipo}")
        if r.trimestre is not None and find_quarter(r.pergunta) is None:
            problemas.append(f"{r.id}: a pergunta não cita o trimestre {r.trimestre}")
    return problemas
