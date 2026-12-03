"""Schema inicial: empresas, documentos e chunks com embeddings pgvector.

Revision ID: 0001
Revises:
Create Date: 2026-12-03

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIMENSIONS = 1536

COMPANIES = [
    {"ticker": "WEGE3", "name": "WEG S.A.", "sector": "Máquinas e equipamentos"},
    {"ticker": "MGLU3", "name": "Magazine Luiza S.A.", "sector": "Varejo"},
    {"ticker": "ITUB4", "name": "Itaú Unibanco Holding S.A.", "sector": "Bancos"},
    {
        "ticker": "PETR4",
        "name": "Petróleo Brasileiro S.A. - Petrobras",
        "sector": "Petróleo e gás",
    },
]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "companies",
        sa.Column("ticker", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sector", sa.Text(), nullable=True),
    )

    op.create_table(
        "documents",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("ticker", sa.Text(), sa.ForeignKey("companies.ticker"), nullable=False),
        sa.Column("quarter_label", sa.Text(), nullable=False),
        sa.Column("fiscal_year", sa.SmallInteger(), nullable=False),
        sa.Column("fiscal_quarter", sa.SmallInteger(), nullable=False),
        sa.Column("published_at", sa.Date(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("sha256", sa.CHAR(64), nullable=True, unique=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("fiscal_quarter BETWEEN 1 AND 4", name="documents_fiscal_quarter_range"),
        sa.CheckConstraint(
            "status IN ('pending', 'extracted', 'embedded', 'failed')",
            name="documents_status_values",
        ),
        sa.UniqueConstraint("ticker", "fiscal_year", "fiscal_quarter"),
    )

    op.create_table(
        "chunks",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "document_id",
            sa.BigInteger(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.Text(), nullable=False),
        sa.Column("fiscal_year", sa.SmallInteger(), nullable=False),
        sa.Column("fiscal_quarter", sa.SmallInteger(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=True),
        sa.Column("embedding", Vector(EMBEDDING_DIMENSIONS), nullable=True),
        sa.Column("embedding_model", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("kind IN ('text', 'table')", name="chunks_kind_values"),
        sa.UniqueConstraint("document_id", "chunk_index"),
    )

    op.create_index(
        "ix_chunks_ticker_fiscal",
        "chunks",
        ["ticker", "fiscal_year", "fiscal_quarter"],
    )
    op.create_index(
        "ix_chunks_embedding_hnsw",
        "chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.create_index(
        "ix_chunks_document_pending_embedding",
        "chunks",
        ["document_id"],
        postgresql_where=sa.text("embedding IS NULL"),
    )

    companies = sa.table(
        "companies",
        sa.column("ticker", sa.Text()),
        sa.column("name", sa.Text()),
        sa.column("sector", sa.Text()),
    )
    op.bulk_insert(companies, COMPANIES)


def downgrade() -> None:
    op.drop_index("ix_chunks_document_pending_embedding", table_name="chunks")
    op.drop_index("ix_chunks_embedding_hnsw", table_name="chunks")
    op.drop_index("ix_chunks_ticker_fiscal", table_name="chunks")
    op.drop_table("chunks")
    op.drop_table("documents")
    op.drop_table("companies")
    # A extensão vector não é removida: pode ser usada por outros objetos do banco.
