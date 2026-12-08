"""Migração 0005, busca full-text, modo híbrido e recusa por limiar, contra Postgres real.

Gemini e DeepSeek são falsos. Os embeddings são vetores unitários (um eixo por trecho), então a
similaridade é 1 no mesmo eixo e 0 nos outros: cada teste controla o top-1 vetorial.
"""

import datetime as dt

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from ridar.clients.deepseek import LLMReply
from ridar.core.config import BACKEND_DIR
from ridar.db.models import Chunk, Document
from ridar.rag.empresas import nomes_b3
from ridar.rag.query import Quarter, QueryFilters, resolve_filters
from ridar.rag.search import Busca, ConfigBusca, buscar_trechos, search_chunks, search_chunks_fts
from ridar.rag.service import AskOutcome, ask, load_companies

MODELO = "gemini-embedding-001@1536"
DIMS = 1536
PERGUNTA_LUCRO = "Qual foi o lucro líquido da WEG no 3T26?"
FILTRO_3T26 = QueryFilters(
    ticker=None, quarter=Quarter(2026, 3), out_of_scope=False, empresas_citadas=()
)


def _vetor(eixo: int) -> list[float]:
    v = [0.0] * DIMS
    v[eixo] = 1.0
    return v


class _Embedder:
    def __init__(self, vetor: list[float]) -> None:
        self.vetor = vetor

    def embed_query(self, text: str) -> list[float]:
        return self.vetor


class _LLM:
    """Recusa sempre; só conta as chamadas, para provar se o modelo foi acionado."""

    model = "deepseek-flash"

    def __init__(self) -> None:
        self.chamadas = 0

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        self.chamadas += 1
        conteudo = '{"answer": null, "refused": true, "reason": "no_relevant_context", "cited": []}'
        return LLMReply(content=conteudo, input_tokens=10, output_tokens=5, cache_hit_tokens=0)


def _inserir_chunk(engine: Engine, conteudo: str) -> int:
    """Chunk avulso em documento 3T26 da WEG, sem embedding: uso da migração."""
    with engine.begin() as conn:
        doc_id = conn.execute(
            text(
                "INSERT INTO documents "
                "(ticker, quarter_label, fiscal_year, fiscal_quarter, status) "
                "VALUES ('WEGE3', '3T26', 2026, 3, 'embedded') RETURNING id"
            )
        ).scalar_one()
        return int(
            conn.execute(
                text(
                    "INSERT INTO chunks (document_id, ticker, fiscal_year, fiscal_quarter, page, "
                    "kind, chunk_index, content) VALUES (:d, 'WEGE3', 2026, 3, 1, 'text', 0, :c) "
                    "RETURNING id"
                ),
                {"d": doc_id, "c": conteudo},
            ).scalar_one()
        )


def _documento(session: Session, trimestre: int) -> Document:
    doc = Document(
        ticker="WEGE3",
        quarter_label=f"{trimestre}T26",
        fiscal_year=2026,
        fiscal_quarter=trimestre,
        published_at=dt.date(2026, 10, 21),
        source_url=f"https://files.example.invalid/weg-{trimestre}t26.pdf",
        sha256=str(trimestre) * 64,
        status="embedded",
    )
    session.add(doc)
    session.flush()
    return doc


def _trecho(doc: Document, indice: int, conteudo: str, vetor: list[float]) -> Chunk:
    return Chunk(
        document_id=doc.id,
        ticker="WEGE3",
        fiscal_year=2026,
        fiscal_quarter=doc.fiscal_quarter,
        page=1,
        kind="text",
        chunk_index=indice,
        content=conteudo,
        token_count=10,
        embedding=vetor,
        embedding_model=MODELO,
    )


def _base_com_trecho_so_no_texto(engine: Engine) -> int:
    """Oito trechos no eixo 0 (parecidos com a pergunta) e um com 'lucro' no eixo 5 (longe)."""
    with Session(engine) as session, session.begin():
        doc = _documento(session, 3)
        for i in range(8):
            session.add(_trecho(doc, i, f"Tema de energia {i}.", _vetor(0)))
        longe = _trecho(doc, 8, "Lucro líquido de R$ 5 milhões.", _vetor(5))
        session.add(longe)
        session.flush()
        return int(longe.id)


def _buscar(engine: Engine, vetor: list[float], config: ConfigBusca) -> Busca:
    with Session(engine) as session:
        companies = load_companies(session)
    nomes = nomes_b3()
    filtros = resolve_filters(
        PERGUNTA_LUCRO, ticker=None, quarter=None, companies=companies, nomes=nomes
    )
    with Session(engine) as session, session.begin():
        return buscar_trechos(
            session,
            query_vector=vetor,
            pergunta=PERGUNTA_LUCRO,
            nomes=nomes,
            embedding_model=MODELO,
            filters=filtros,
            k=8,
            config=config,
        )


def _perguntar(engine: Engine, vetor: list[float], llm: _LLM, busca: ConfigBusca) -> AskOutcome:
    return ask(
        PERGUNTA_LUCRO,
        ticker=None,
        quarter=None,
        engine=engine,
        embedder=_Embedder(vetor),
        llm=llm,
        embedding_model=MODELO,
        top_k=8,
        min_similarity=0.68,
        log_to_db=False,
        busca=busca,
    )


def test_coluna_gerada_e_indice_gin_existem(engine: Engine) -> None:
    with engine.connect() as conn:
        gerada = conn.execute(
            text(
                "SELECT is_generated FROM information_schema.columns "
                "WHERE table_name = 'chunks' AND column_name = 'busca_tsv'"
            )
        ).scalar_one()
        indice = conn.execute(
            text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_chunks_busca_tsv'")
        ).scalar_one()

    assert gerada == "ALWAYS"
    assert "USING gin" in indice


def test_full_text_acha_flexao_do_portugues(engine: Engine) -> None:
    chunk_id = _inserir_chunk(engine, "A receita líquida cresceu 12% no trimestre.")

    with engine.connect() as conn:
        # 'receitas' (plural) casa com 'receita' pelo stemmer de 'portuguese'; 'ausente' não casa.
        ids = (
            conn.execute(
                text(
                    "SELECT id FROM chunks WHERE busca_tsv @@ "
                    "to_tsquery('portuguese'::regconfig, 'receitas | ausente')"
                )
            )
            .scalars()
            .all()
        )

    assert ids == [chunk_id]


def test_downgrade_remove_coluna_e_indice_e_upgrade_volta(engine: Engine) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0004")
    with engine.connect() as conn:
        restam = conn.execute(
            text(
                "SELECT count(*) FROM information_schema.columns "
                "WHERE table_name = 'chunks' AND column_name = 'busca_tsv'"
            )
        ).scalar_one()
    assert restam == 0

    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    _inserir_chunk(engine, "Lucro líquido de R$ 5 milhões.")
    with engine.connect() as conn:
        achou = conn.execute(
            text(
                "SELECT count(*) FROM chunks WHERE busca_tsv @@ "
                "to_tsquery('portuguese'::regconfig, 'lucro')"
            )
        ).scalar_one()
    assert achou == 1


def test_fts_usa_or_e_nao_exige_todas_as_palavras(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        doc = _documento(session, 3)
        session.add_all(
            [
                _trecho(doc, 0, "Receita líquida cresceu no trimestre.", _vetor(0)),
                _trecho(doc, 1, "Lucro líquido caiu no trimestre.", _vetor(1)),
            ]
        )
    with Session(engine) as session, session.begin():
        hits = search_chunks_fts(
            session,
            query_vector=_vetor(2),
            embedding_model=MODELO,
            consulta="'receita' | 'lucro'",
            filters=FILTRO_3T26,
            k=10,
        )
    # Nenhum trecho tem as duas palavras; o OR traz os dois.
    assert sorted(h.content[:7] for h in hits) == ["Lucro l", "Receita"]


def test_fts_respeita_filtro_de_trimestre(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        doc2 = _documento(session, 2)
        doc3 = _documento(session, 3)
        session.add_all(
            [
                _trecho(doc2, 0, "Lucro líquido do 2T26.", _vetor(0)),
                _trecho(doc3, 0, "Lucro líquido do 3T26.", _vetor(1)),
            ]
        )
    with Session(engine) as session, session.begin():
        hits = search_chunks_fts(
            session,
            query_vector=_vetor(2),
            embedding_model=MODELO,
            consulta="'lucro'",
            filters=FILTRO_3T26,
            k=10,
        )
    assert [h.content for h in hits] == ["Lucro líquido do 3T26."]


def test_fts_com_consulta_vazia_devolve_lista_vazia(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        hits = search_chunks_fts(
            session,
            query_vector=_vetor(0),
            embedding_model=MODELO,
            consulta="",
            filters=FILTRO_3T26,
            k=10,
        )
    assert hits == []


def test_vetorial_deixa_trecho_so_textual_fora_do_top_8(engine: Engine) -> None:
    longe = _base_com_trecho_so_no_texto(engine)
    with Session(engine) as session, session.begin():
        hits = search_chunks(
            session, query_vector=_vetor(0), embedding_model=MODELO, filters=FILTRO_3T26, k=8
        )
    assert longe not in [h.chunk_id for h in hits]


def test_hibrido_traz_trecho_que_a_vetorial_deixa_fora(engine: Engine) -> None:
    longe = _base_com_trecho_so_no_texto(engine)
    busca = _buscar(engine, _vetor(0), ConfigBusca(modo="hibrida", pool=40, k_rrf=60))
    ids = [h.chunk_id for h in busca.hits]

    assert ids[0] == longe
    assert len(ids) == 8
    # A similaridade do topo continua a do 1º trecho vetorial, não a do trecho promovido.
    assert busca.similaridade_topo == pytest.approx(1.0)


def test_recusa_por_limiar_continua_olhando_so_o_vetorial(engine: Engine) -> None:
    """Vetor da pergunta ortogonal a todos os trechos: top-1 vetorial = 0, abaixo de 0,68.

    O trecho com 'lucro' é achado pelo full-text, mas a recusa não muda: o modelo nem é chamado.
    """
    _base_com_trecho_so_no_texto(engine)
    llm = _LLM()
    outcome = _perguntar(engine, _vetor(9), llm, ConfigBusca(modo="hibrida"))

    assert outcome.refused is True
    assert outcome.refusal_reason == "no_relevant_context"
    assert llm.chamadas == 0


def test_hibrido_com_top_1_vetorial_acima_do_limite_chama_o_llm(engine: Engine) -> None:
    """O limite passa pelo top-1 vetorial; o trecho do full-text entra na lista do modelo."""
    longe = _base_com_trecho_so_no_texto(engine)
    llm = _LLM()
    outcome = _perguntar(engine, _vetor(0), llm, ConfigBusca(modo="hibrida"))

    assert llm.chamadas == 1
    assert outcome.hits[0].chunk_id == longe
