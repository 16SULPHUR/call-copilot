"""Which policies the AI pointed at during a call, and what was done with one click."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _call_id() -> sa.Column[sa.Uuid]:
    return sa.Column(
        "call_id",
        sa.Uuid(),
        sa.ForeignKey("copilot.calls.id", ondelete="CASCADE"),
        primary_key=True,
    )


def upgrade() -> None:
    op.create_table(
        "call_policies",
        _call_id(),
        sa.Column("name", sa.String(40), primary_key=True),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        schema="copilot",
    )
    op.create_table(
        "actions",
        _call_id(),
        sa.Column("name", sa.String(40), primary_key=True),
        sa.Column("order_number", sa.String(40), primary_key=True),
        sa.Column("label", sa.String(60), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=False),
        schema="copilot",
    )


def downgrade() -> None:
    op.drop_table("actions", schema="copilot")
    op.drop_table("call_policies", schema="copilot")
