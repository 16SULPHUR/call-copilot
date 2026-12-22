"""The copilot's own table of calls, with the rule that only one call can be open at a time."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("phone", sa.String(length=16), nullable=True),
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "ringing",
                "active",
                "ended",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calls")),
        schema="copilot",
    )
    op.create_index(
        "uq_calls_one_open",
        "calls",
        [sa.literal_column("(true)")],
        unique=True,
        schema="copilot",
        postgresql_where=sa.text("status <> 'ended'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_calls_one_open",
        table_name="calls",
        schema="copilot",
        postgresql_where=sa.text("status <> 'ended'"),
    )
    op.drop_table("calls", schema="copilot")
