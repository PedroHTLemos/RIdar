"""Gera backend/eval/conjunto.yaml a partir do banco local (nunca do Neon).

Uso: uv run python -m eval.gerar_conjunto [--seed 42] [--saida caminho.yaml]

Os trechos e os itens de recusa são conferidos antes de escrever. O gerador (DeepSeek) só
roda com orçamento disponível em backend/eval/.gastos.json (EVAL_BUDGET_USD).
"""

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import URL, Connection

from eval.amostra import QUOTAS, Sorteado, Trecho, executar_sorteio, montar_pools, trecho_elegivel
from eval.conjunto import escrever, item_de_recusa, item_de_sorteado
from eval.gerador import Gerador
from eval.orcamento import Orcamento, OrcamentoEsgotado, carregar_config
from eval.recusas import RECUSAS, verificar
from ridar.clients.deepseek import DeepSeekClient
from ridar.core.config import get_settings
from ridar.core.db import get_engine
from ridar.rag.excerpt import chunk_unit, strip_header
from ridar.rag.query import CompanyRef, KnowledgeBase, Quarter

SAIDA_PADRAO = Path(__file__).resolve().parent / "conjunto.yaml"
PORTA_LOCAL = 5433
HOSTS_LOCAIS = frozenset({"localhost", "127.0.0.1"})


def garantir_banco_local(url: URL) -> None:
    """A avaliação só roda contra o Postgres do compose (localhost:5433)."""
    if url.host not in HOSTS_LOCAIS or url.port != PORTA_LOCAL:
        raise SystemExit(
            f"recusado: o conjunto só é gerado no banco local ({sorted(HOSTS_LOCAIS)}:"
            f"{PORTA_LOCAL}), não em {url.host}:{url.port}"
        )


def carregar_trechos(conn: Connection) -> list[Trecho]:
    linhas = conn.execute(
        text(
            "select ch.id, ch.ticker, ch.fiscal_year, ch.fiscal_quarter, ch.page, ch.kind, "
            "ch.content from chunks ch where ch.embedding is not null and ch.ticker = any(:t)"
        ),
        {"t": list(QUOTAS["numero_direto"])},
    ).all()
    trechos = [
        Trecho(
            chunk_id=int(r.id),
            ticker=str(r.ticker),
            quarter=Quarter(int(r.fiscal_year), int(r.fiscal_quarter)),
            pagina=int(r.page),
            kind=str(r.kind),
            unidade=chunk_unit(str(r.content)),
            texto=strip_header(str(r.content)),
        )
        for r in linhas
    ]
    return [t for t in trechos if trecho_elegivel(t.texto)]


def carregar_base(conn: Connection) -> tuple[KnowledgeBase, list[CompanyRef], dict[str, list[str]]]:
    quarters: dict[str, set[Quarter]] = defaultdict(set)
    for r in conn.execute(
        text("select ticker, fiscal_year, fiscal_quarter from documents where status = 'embedded'")
    ):
        quarters[str(r.ticker)].add(Quarter(int(r.fiscal_year), int(r.fiscal_quarter)))
    companies = [
        CompanyRef(ticker=str(r.ticker), name=str(r.name))
        for r in conn.execute(text("select ticker, name from companies"))
    ]
    textos: dict[str, list[str]] = defaultdict(list)
    for r in conn.execute(text("select ticker, content from chunks")):
        textos[str(r.ticker)].append(str(r.content))
    kb = KnowledgeBase(quarters={t: frozenset(qs) for t, qs in quarters.items()})
    return kb, companies, dict(textos)


def numerar(sorteados: list[Sorteado]) -> list[dict[str, Any]]:
    contagem: dict[str, int] = defaultdict(int)
    itens: list[dict[str, Any]] = []
    for s in sorteados:
        contagem[s.tipo] += 1
        itens.append(item_de_sorteado(s, contagem[s.tipo]))
    return itens


def imprimir_tabela(itens: list[dict[str, Any]]) -> None:
    print(f"{'id':<5} {'tipo':<17} {'ticker':<6} {'tri':<5} {'pág':<4} pergunta → resposta")
    for i in itens:
        resposta = i["resposta_esperada"] or "(recusa)"
        pagina = "-" if i["pagina"] is None else str(i["pagina"])
        print(
            f"{i['id']:<5} {i['tipo']:<17} {i['ticker'] or '-':<6} {i['trimestre'] or '-':<5} "
            f"{pagina:<4} {i['pergunta']} → {resposta}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--saida", type=Path, default=SAIDA_PADRAO)
    args = parser.parse_args(argv)

    settings = get_settings()
    config = carregar_config(settings)
    if settings.deepseek_api_key is None:
        print("DEEPSEEK_API_KEY ausente: sem ela o gerador não roda.", file=sys.stderr)
        return 1
    engine = get_engine()
    garantir_banco_local(engine.url)

    with engine.connect() as conn:
        trechos = carregar_trechos(conn)
        kb, companies, textos = carregar_base(conn)

    pools = montar_pools(trechos, args.seed)
    orcamento = Orcamento(config.teto_usd)
    gasto_inicial = orcamento.gasto_usd()
    cliente = DeepSeekClient(
        api_key=settings.deepseek_api_key.get_secret_value(),
        base_url=settings.deepseek_base_url,
        model=config.modelo,
    )
    gerador = Gerador(cliente, orcamento, config)
    try:
        sorteados, descartes = executar_sorteio(pools, gerador.gerar, QUOTAS)
    except OrcamentoEsgotado as exc:
        print(f"parado: {exc}", file=sys.stderr)
        return 2

    problemas = verificar(RECUSAS, kb, companies, textos)
    if problemas:
        print("recusas inválidas:\n  " + "\n  ".join(problemas), file=sys.stderr)
        return 1

    itens = numerar(sorteados) + [item_de_recusa(r) for r in RECUSAS]
    escrever(itens, args.saida)
    imprimir_tabela(itens)

    gasto_run = orcamento.gasto_usd() - gasto_inicial
    print(
        f"\nsaída: {args.saida}\nitens: {len(itens)} ({len(sorteados)} perguntas, "
        f"{len(RECUSAS)} recusas) · descartes do sorteio: {descartes}"
    )
    print(
        f"custo desta geração: US$ {gasto_run:.4f} · gasto acumulado da avaliação: "
        f"US$ {orcamento.gasto_usd():.4f} de US$ {config.teto_usd:.2f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
