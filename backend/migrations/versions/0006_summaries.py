"""Call summaries, and what we promised as a part of earlier contact."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def _choice(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def upgrade() -> None:
    op.create_table(
        "summaries",
        sa.Column("call_id", sa.Uuid(), nullable=False),
        sa.Column("status", _choice("status", "open", "saved", "skipped"), nullable=False),
        sa.Column("written", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["call_id"], ["copilot.calls.id"], name=op.f("fk_summaries_call_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("call_id", name=op.f("pk_summaries")),
        schema="copilot",
    )
    op.create_table(
        "summary_fields",
        sa.Column("call_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("source", _choice("source", "ai", "person"), nullable=False),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("line", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["call_id"],
            ["copilot.summaries.call_id"],
            name=op.f("fk_summary_fields_call_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("call_id", "name", name=op.f("pk_summary_fields")),
        schema="copilot",
    )
    for column in (
        sa.Column("outcome", _choice("outcome", "solved", "follow_up", "customer", "unsolved")),
        sa.Column("promise", sa.Text()),
        sa.Column("promise_on", sa.Date()),
        sa.Column("submission", sa.Uuid()),
    ):
        op.add_column("contacts", column, schema="company")
    op.create_unique_constraint(
        op.f("uq_contacts_submission"), "contacts", ["submission"], schema="company"
    )


def downgrade() -> None:
    for column in ("submission", "promise_on", "promise", "outcome"):
        op.drop_column("contacts", column, schema="company")  # takes its constraint along
    op.drop_table("summary_fields", schema="copilot")
    op.drop_table("summaries", schema="copilot")
