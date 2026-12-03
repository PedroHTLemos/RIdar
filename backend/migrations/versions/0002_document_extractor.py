"""Rastreabilidade: guarda o extrator que gerou os chunks de cada documento.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # NULL nos documentos antigos: a ingestão os reprocessa na próxima execução.
    op.add_column("documents", sa.Column("extractor", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("documents", "extractor")
