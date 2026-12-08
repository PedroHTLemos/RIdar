"""Limites da demo: custo por pergunta, chamada de provedor, erro e novos motivos de recusa.

Só ALTER TABLE em ask_logs: o papel ridar_api já tem SELECT e INSERT na tabela.

Revision ID: 0005
Revises: 0003
Create Date: 2026-12-08

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_REASONS = "'no_relevant_context', 'quarter_not_in_base', 'company_not_in_base', 'out_of_scope'"
NEW_REASONS = OLD_REASONS + ", 'daily_limit', 'budget_exhausted'"


def upgrade() -> None:
    op.add_column(
        "ask_logs",
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "ask_logs",
        sa.Column("provider_called", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("ask_logs", sa.Column("error", sa.Text(), nullable=True))
    op.drop_constraint("ask_logs_refusal_reason_values", "ask_logs", type_="check")
    op.create_check_constraint(
        "ask_logs_refusal_reason_values",
        "ask_logs",
        f"refusal_reason IS NULL OR refusal_reason IN ({NEW_REASONS})",
    )


def downgrade() -> None:
    op.drop_constraint("ask_logs_refusal_reason_values", "ask_logs", type_="check")
    op.create_check_constraint(
        "ask_logs_refusal_reason_values",
        "ask_logs",
        f"refusal_reason IS NULL OR refusal_reason IN ({OLD_REASONS})",
    )
    op.drop_column("ask_logs", "error")
    op.drop_column("ask_logs", "provider_called")
    op.drop_column("ask_logs", "cost_usd")
