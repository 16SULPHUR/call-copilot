"""Companies with their own forms, outcomes and words.

What used to be a fixed list in the code is now data. So the database can no longer check a kind of
form or an outcome against such a list; the profile of the company does that.

What is known about an order used to have a column for each fact. An internet provider knows other
things about a connection than a shop about an order. So these facts are now kept together as JSON.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

KINDS = ("return", "repair", "complaint", "callback")
OUTCOMES = ("solved", "follow_up", "customer", "unsolved")
STATUSES = ("placed", "shipped", "delivered", "returned", "cancelled")
# The columns that were limited to a fixed list: schema, table, column, the list.
WERE_FIXED = (
    ("copilot", "drafts", "kind", KINDS),
    ("company", "requests", "kind", KINDS),
    ("company", "contacts", "outcome", OUTCOMES),
    ("company", "orders", "status", STATUSES),
)


def upgrade() -> None:
    op.add_column(
        "workspaces",
        sa.Column("company", sa.String(40), nullable=False, server_default="appliances"),
        schema="copilot",
    )
    op.alter_column("workspaces", "company", server_default=None, schema="copilot")
    op.add_column("workspaces", sa.Column("profile", JSONB()), schema="copilot")
    op.add_column(
        "workspaces",
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        schema="copilot",
    )
    op.alter_column("workspaces", "version", server_default=None, schema="copilot")

    for schema, table, column, _ in WERE_FIXED:
        op.drop_constraint(op.f(f"ck_{table}_{column}"), table, schema=schema, type_="check")
        op.alter_column(table, column, type_=sa.String(40), schema=schema)
    # A request that somebody made in the help desk itself has no form.
    op.alter_column("requests", "kind", nullable=True, schema="company")

    op.alter_column("orders", "placed_on", new_column_name="started_on", schema="company")
    for table in ("orders", "order_items"):
        op.add_column(
            table,
            sa.Column("facts", JSONB(), nullable=False, server_default="{}"),
            schema="company",
        )
        op.alter_column(table, "facts", server_default=None, schema="company")
    op.execute("""
        UPDATE company.orders SET facts = jsonb_strip_nulls(jsonb_build_object(
            'bought_through', bought_through,
            'promised_on', promised_on,
            'delivered_on', delivered_on
        ))
    """)
    op.execute("""
        UPDATE company.order_items SET facts =
            jsonb_strip_nulls(jsonb_build_object('warranty_until', warranty_until))
    """)
    for column in ("bought_through", "promised_on", "delivered_on"):
        op.drop_column("orders", column, schema="company")
    op.drop_column("order_items", "warranty_until", schema="company")


def downgrade() -> None:
    # Only for a database whose companies are all shops. Others don't fit into the old columns.
    op.add_column("order_items", sa.Column("warranty_until", sa.Date()), schema="company")
    op.execute("UPDATE company.order_items SET warranty_until = (facts->>'warranty_until')::date")
    op.add_column("orders", sa.Column("bought_through", sa.String(40)), schema="company")
    op.add_column("orders", sa.Column("promised_on", sa.Date()), schema="company")
    op.add_column("orders", sa.Column("delivered_on", sa.Date()), schema="company")
    op.execute("""
        UPDATE company.orders SET
            bought_through = coalesce(facts->>'bought_through', 'Unknown'),
            promised_on = coalesce((facts->>'promised_on')::date, started_on),
            delivered_on = (facts->>'delivered_on')::date
    """)
    op.alter_column("orders", "bought_through", nullable=False, schema="company")
    op.alter_column("orders", "promised_on", nullable=False, schema="company")
    for table in ("orders", "order_items"):
        op.drop_column(table, "facts", schema="company")
    op.alter_column("orders", "started_on", new_column_name="placed_on", schema="company")

    op.execute("DELETE FROM company.requests WHERE kind IS NULL")
    op.alter_column("requests", "kind", nullable=False, schema="company")
    for schema, table, column, values in WERE_FIXED:
        op.alter_column(table, column, type_=sa.String(20), schema=schema)
        allowed = ", ".join(f"'{value}'" for value in values)
        op.create_check_constraint(
            op.f(f"ck_{table}_{column}"), table, f"{column} IN ({allowed})", schema=schema
        )
    for column in ("version", "profile", "company"):
        op.drop_column("workspaces", column, schema="copilot")
