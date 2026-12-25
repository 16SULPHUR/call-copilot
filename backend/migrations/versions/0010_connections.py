"""Each company's own store and help desk, and which Zoho ticket belongs to which form."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def _workspace_id(**more: bool) -> sa.Column[int]:
    return sa.Column(
        "workspace_id",
        sa.Integer(),
        sa.ForeignKey("copilot.workspaces.id", ondelete="CASCADE"),
        nullable=False,
        **more,
    )


def upgrade() -> None:
    op.create_table(
        "connections",
        _workspace_id(primary_key=True),
        sa.Column(
            "kind",
            sa.Enum(
                "store",
                "help_desk",
                name="kind",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            primary_key=True,
        ),
        sa.Column("service", sa.String(40), nullable=False),
        sa.Column("account", sa.String(200), nullable=False),
        sa.Column("keys", sa.LargeBinary(), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "connected_by",
            sa.Integer(),
            sa.ForeignKey("copilot.people.id", ondelete="SET NULL"),
            nullable=True,
        ),
        schema="copilot",
    )
    op.create_table(
        "zoho_tickets",
        sa.Column("submission", sa.Uuid(), primary_key=True),
        _workspace_id(),
        sa.Column("account", sa.String(40), nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=False),
        sa.Column("contact_id", sa.String(40), nullable=True),
        sa.Column("ticket_id", sa.String(40), nullable=True),
        sa.Column("reference", sa.String(40), nullable=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("order_number", sa.String(40), nullable=True),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("opened_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column("closed", sa.Boolean(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        schema="copilot",
    )
    op.create_index(
        "ix_zoho_tickets_workspace_id_customer_id",
        "zoho_tickets",
        ["workspace_id", "customer_id"],
        schema="copilot",
    )


def downgrade() -> None:
    op.drop_table("zoho_tickets", schema="copilot")
    op.drop_table("connections", schema="copilot")
