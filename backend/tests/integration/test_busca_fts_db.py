"""Migração 0005 (coluna tsvector gerada e índice GIN) contra Postgres real."""

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from ridar.core.config import BACKEND_DIR


def _inserir_chunk(engine: Engine, conteudo: str) -> int:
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
