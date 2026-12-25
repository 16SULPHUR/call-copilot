"""Login: people, their sessions, and a workspace that keeps visitors of the demo apart.

Everything saved so far moves into the team's workspace. Earlier calls had no owner, so they go to a
"Before login" person, which nobody can sign in as.
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

TIME = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("expires_at", TIME, nullable=True),
        sa.Column("ai_questions", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspaces")),
        schema="copilot",
    )
    op.create_table(
        "people",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("password_hash", sa.String(length=200), nullable=True),
        sa.Column("must_change_password", sa.Boolean(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "admin",
                "support",
                "visitor",
                name="role",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", TIME, nullable=False),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_people_small_letters")),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["copilot.workspaces.id"],
            name=op.f("fk_people_workspace_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_people")),
        schema="copilot",
    )
    op.create_index("uq_people_email", "people", ["email"], unique=True, schema="copilot")
    op.create_index(op.f("ix_people_workspace_id"), "people", ["workspace_id"], schema="copilot")
    op.create_table(
        "sessions",
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", TIME, nullable=False),
        sa.ForeignKeyConstraint(
            ["person_id"],
            ["copilot.people.id"],
            name=op.f("fk_sessions_person_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("fingerprint", name=op.f("pk_sessions")),
        schema="copilot",
    )
    op.create_index(op.f("ix_sessions_person_id"), "sessions", ["person_id"], schema="copilot")
    op.create_index(op.f("ix_sessions_expires_at"), "sessions", ["expires_at"], schema="copilot")
    op.create_table(
        "demo_days",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("ai_questions", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("day", name=op.f("pk_demo_days")),
        schema="copilot",
    )

    # The team's workspace gets the first number the counter hands out, which is 1. See TEAM.
    op.execute("INSERT INTO copilot.workspaces (created_at, ai_questions) VALUES (now(), 0)")
    op.execute(
        "INSERT INTO copilot.people "
        "(workspace_id, name, must_change_password, role, active, created_at) "
        "VALUES (1, 'Before login', false, 'support', false, now())"
    )

    # A new column that must be filled in takes three steps: add it empty, fill it, then insist.
    op.add_column("calls", sa.Column("person_id", sa.Integer()), schema="copilot")
    op.execute("UPDATE copilot.calls SET person_id = 1")
    op.alter_column("calls", "person_id", nullable=False, schema="copilot")
    op.create_foreign_key(
        op.f("fk_calls_person_id"),
        "calls",
        "people",
        ["person_id"],
        ["id"],
        source_schema="copilot",
        referent_schema="copilot",
        ondelete="CASCADE",
    )
    op.add_column("calls", sa.Column("customer_name", sa.String(length=200)), schema="copilot")
    # With a Shopify store the names aren't here, so those old calls show the phone number.
    op.execute(
        "UPDATE copilot.calls SET customer_name = customers.name "
        "FROM company.customers WHERE customers.id = calls.customer_id"
    )
    op.create_index(
        "ix_calls_person_id_started_at", "calls", ["person_id", "started_at"], schema="copilot"
    )
    # One open call for each person, instead of one for everybody.
    op.drop_index("uq_calls_one_open", table_name="calls", schema="copilot")
    op.create_index(
        "uq_calls_one_open",
        "calls",
        ["person_id"],
        unique=True,
        schema="copilot",
        postgresql_where=sa.text("status <> 'ended'"),
    )

    for table in ("customers", "requests", "contacts"):
        op.add_column(table, sa.Column("workspace_id", sa.Integer()), schema="company")
        rows = sa.table(table, sa.column("workspace_id"), schema="company")
        op.execute(sa.update(rows).values(workspace_id=1))
        op.alter_column(table, "workspace_id", nullable=False, schema="company")
        op.create_foreign_key(
            op.f(f"fk_{table}_workspace_id"),
            table,
            "workspaces",
            ["workspace_id"],
            ["id"],
            source_schema="company",
            referent_schema="copilot",
            ondelete="CASCADE",
        )
        op.create_index(op.f(f"ix_{table}_workspace_id"), table, ["workspace_id"], schema="company")
    op.add_column("contacts", sa.Column("promise_kept_on", sa.Date()), schema="company")

    # The same order number and reference may now exist once in every workspace.
    op.drop_constraint("uq_orders_number", "orders", schema="company", type_="unique")
    op.create_index(op.f("ix_orders_number"), "orders", ["number"], schema="company")
    op.drop_constraint("uq_requests_reference", "requests", schema="company", type_="unique")
    op.create_unique_constraint(
        op.f("uq_requests_workspace_id"),
        "requests",
        ["workspace_id", "reference"],
        schema="company",
    )
    _link_orders(ondelete="CASCADE")


def downgrade() -> None:
    # The demos go first. The old tables have no way to keep them apart from the team's data.
    op.execute("DELETE FROM copilot.workspaces WHERE id <> 1")
    _link_orders(ondelete=None)
    op.drop_constraint("uq_requests_workspace_id", "requests", schema="company", type_="unique")
    op.create_unique_constraint(
        op.f("uq_requests_reference"), "requests", ["reference"], schema="company"
    )
    op.drop_index("ix_orders_number", table_name="orders", schema="company")
    op.create_unique_constraint(op.f("uq_orders_number"), "orders", ["number"], schema="company")
    op.drop_column("contacts", "promise_kept_on", schema="company")
    for table in ("customers", "requests", "contacts"):
        op.drop_column(table, "workspace_id", schema="company")  # takes its index and link along

    # Several people may be on the phone, but the old index allows one call. So everybody hangs up.
    op.execute(
        "UPDATE copilot.calls SET status = 'ended', ended_at = now() WHERE status <> 'ended'"
    )
    op.drop_index("uq_calls_one_open", table_name="calls", schema="copilot")
    op.create_index(
        "uq_calls_one_open",
        "calls",
        [sa.literal_column("(true)")],
        unique=True,
        schema="copilot",
        postgresql_where=sa.text("status <> 'ended'"),
    )
    op.drop_column("calls", "customer_name", schema="copilot")
    op.drop_column("calls", "person_id", schema="copilot")
    for table in ("demo_days", "sessions", "people", "workspaces"):
        op.drop_table(table, schema="copilot")


def _link_orders(ondelete: str | None) -> None:
    """With CASCADE, deleting a workspace takes its customers along, with their orders and items."""
    for table, column, parent in (
        ("orders", "customer_id", "customers"),
        ("order_items", "order_id", "orders"),
    ):
        name = f"fk_{table}_{column}"
        op.drop_constraint(name, table, schema="company", type_="foreignkey")
        op.create_foreign_key(
            name,
            table,
            parent,
            [column],
            ["id"],
            source_schema="company",
            referent_schema="company",
            ondelete=ondelete,
        )
