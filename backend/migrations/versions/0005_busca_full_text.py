"""Busca full-text: coluna tsvector gerada a partir do texto do chunk, com índice GIN.

O cabeçalho do chunk (Seção, Unidade, Colunas) já está em content, então o tsvector cobre
título, seção e unidade sem coluna extra. Configuração 'portuguese', sem unaccent: a função
wrapper IMMUTABLE só entra se a medição mostrar ganho com acentos removidos.

Só ADD COLUMN e CREATE INDEX em chunks. A coluna é reescrita para cada linha existente
(STORED), então a migração é proporcional ao tamanho da base.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-08

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE chunks ADD COLUMN busca_tsv tsvector "
        "GENERATED ALWAYS AS (to_tsvector('portuguese'::regconfig, content)) STORED"
    )
    op.create_index(
        "ix_chunks_busca_tsv",
        "chunks",
        ["busca_tsv"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_chunks_busca_tsv", table_name="chunks")
    op.drop_column("chunks", "busca_tsv")
