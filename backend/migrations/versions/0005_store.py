"""Lets the customers and orders live in a Shopify store.

The help desk and the calls used to point at rows of our own customers and orders tables. With a
store, those rows don't exist here. So they now keep plain values: the customer's id, and the order
number people say on the phone. Shopify's ids are longer, so the column needs more room as well.
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("calls", "customer_id", type_=sa.BigInteger(), schema="copilot")
    for table in ("requests", "contacts"):
        name = f"fk_{table}_customer_id"
        op.drop_constraint(name, table, schema="company", type_="foreignkey")
        op.alter_column(table, "customer_id", type_=sa.BigInteger(), schema="company")

    op.add_column("requests", sa.Column("order_number", sa.String(length=20)), schema="company")
    op.execute(
        "UPDATE company.requests SET order_number = orders.number "
        "FROM company.orders WHERE orders.id = requests.order_id"
    )
    op.drop_constraint("fk_requests_order_id", "requests", schema="company", type_="foreignkey")
    op.drop_column("requests", "order_id", schema="company")


def downgrade() -> None:
    """Only works while no Shopify customer is in the tables: their ids don't fit in the old ones.

    PostgreSQL then stops with an error and changes nothing.
    """
    op.add_column("requests", sa.Column("order_id", sa.Integer()), schema="company")
    op.execute(
        "UPDATE company.requests SET order_id = orders.id "
        "FROM company.orders WHERE orders.number = requests.order_number"
    )
    op.create_foreign_key(
        "fk_requests_order_id",
        "requests",
        "orders",
        ["order_id"],
        ["id"],
        source_schema="company",
        referent_schema="company",
    )
    op.drop_column("requests", "order_number", schema="company")
    for table in ("requests", "contacts"):
        op.alter_column(table, "customer_id", type_=sa.Integer(), schema="company")
        op.create_foreign_key(
            f"fk_{table}_customer_id",
            table,
            "customers",
            ["customer_id"],
            ["id"],
            source_schema="company",
            referent_schema="company",
        )
    op.alter_column("calls", "customer_id", type_=sa.Integer(), schema="copilot")
