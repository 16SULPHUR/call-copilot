"""The made-up company's tables.

Alembic wrote this file by comparing the table classes with an empty database. Only the two schema
lines were added by hand, because Alembic doesn't create schemas by itself.

Never edit a migration that has already run somewhere. Add a new one instead, or databases that ran
the old version will quietly differ from new ones.
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA company")
    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=16), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("street_address", sa.Text(), nullable=False),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("languages", sa.String(length=80), nullable=False),
        sa.Column("customer_since", sa.Date(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
        schema="company",
    )
    op.create_index(
        op.f("ix_customers_phone"), "customers", ["phone"], unique=False, schema="company"
    )
    op.create_table(
        "contacts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(length=40), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("happened_on", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["company.customers.id"], name=op.f("fk_contacts_customer_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contacts")),
        schema="company",
    )
    op.create_index(
        op.f("ix_contacts_customer_id"), "contacts", ["customer_id"], unique=False, schema="company"
    )
    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("number", sa.String(length=20), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("bought_through", sa.String(length=40), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "placed",
                "shipped",
                "delivered",
                "returned",
                "cancelled",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("placed_on", sa.Date(), nullable=False),
        sa.Column("promised_on", sa.Date(), nullable=False),
        sa.Column("delivered_on", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["company.customers.id"], name=op.f("fk_orders_customer_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
        sa.UniqueConstraint("number", name=op.f("uq_orders_number")),
        schema="company",
    )
    op.create_index(
        op.f("ix_orders_customer_id"), "orders", ["customer_id"], unique=False, schema="company"
    )
    op.create_table(
        "order_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price_paise", sa.Integer(), nullable=False),
        sa.Column("warranty_until", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["order_id"], ["company.orders.id"], name=op.f("fk_order_items_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
        schema="company",
    )
    op.create_index(
        op.f("ix_order_items_order_id"), "order_items", ["order_id"], unique=False, schema="company"
    )
    op.create_table(
        "requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("reference", sa.String(length=20), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "return",
                "repair",
                "complaint",
                "callback",
                name="kind",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "open",
                "in_progress",
                "closed",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("opened_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["company.customers.id"], name=op.f("fk_requests_customer_id")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["company.orders.id"], name=op.f("fk_requests_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_requests")),
        sa.UniqueConstraint("reference", name=op.f("uq_requests_reference")),
        schema="company",
    )
    op.create_index(
        op.f("ix_requests_customer_id"), "requests", ["customer_id"], unique=False, schema="company"
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_requests_customer_id"), table_name="requests", schema="company")
    op.drop_table("requests", schema="company")
    op.drop_index(op.f("ix_order_items_order_id"), table_name="order_items", schema="company")
    op.drop_table("order_items", schema="company")
    op.drop_index(op.f("ix_orders_customer_id"), table_name="orders", schema="company")
    op.drop_table("orders", schema="company")
    op.drop_index(op.f("ix_contacts_customer_id"), table_name="contacts", schema="company")
    op.drop_table("contacts", schema="company")
    op.drop_index(op.f("ix_customers_phone"), table_name="customers", schema="company")
    op.drop_table("customers", schema="company")
    op.execute("DROP SCHEMA company")
