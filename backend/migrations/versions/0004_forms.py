"""Form drafts, and a mark on requests that stops the same form from being filed twice."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _choice(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def upgrade() -> None:
    op.create_table(
        "drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("call_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind", _choice("kind", "return", "repair", "complaint", "callback"), nullable=False
        ),
        sa.Column("chosen_by", _choice("chosen_by", "ai", "person"), nullable=False),
        sa.Column("status", _choice("status", "open", "approved", "discarded"), nullable=False),
        sa.Column("reference", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["call_id"], ["copilot.calls.id"], name=op.f("fk_drafts_call_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drafts")),
        schema="copilot",
    )
    op.create_index(op.f("ix_drafts_call_id"), "drafts", ["call_id"], schema="copilot")
    op.create_index(
        "uq_drafts_one_open",
        "drafts",
        ["call_id"],
        unique=True,
        schema="copilot",
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_table(
        "draft_fields",
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("source", _choice("source", "ai", "person"), nullable=False),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("line", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["draft_id"],
            ["copilot.drafts.id"],
            name=op.f("fk_draft_fields_draft_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("draft_id", "name", name=op.f("pk_draft_fields")),
        schema="copilot",
    )
    op.add_column("requests", sa.Column("submission", sa.Uuid(), nullable=True), schema="company")
    op.create_unique_constraint(
        op.f("uq_requests_submission"), "requests", ["submission"], schema="company"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("uq_requests_submission"), "requests", schema="company", type_="unique")
    op.drop_column("requests", "submission", schema="company")
    op.drop_table("draft_fields", schema="copilot")
    op.drop_table("drafts", schema="copilot")
