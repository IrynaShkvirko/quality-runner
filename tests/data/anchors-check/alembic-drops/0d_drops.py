"""drops: constraints, a unique index and a column (Alembic revision on top of the `alembic` fixture, down_revision b2)"""
from alembic import op

revision = "c3"
down_revision = "b2"


def upgrade():
    op.drop_constraint("orders_org_id_fkey", "orders", type_="foreignkey")       # Postgres default name of a column FK
    op.drop_index(op.f("ix_orders_title"), table_name="orders")                 # the unique index on title
    op.drop_column("orders", "legacy_code")
    op.create_unique_constraint("uq_prio", "orders", ["priority"])
    op.create_unique_constraint("uq_prio_status", "orders", ["priority", "status"])
    op.drop_constraint("uq_prio", "orders", type_="unique")                     # uq_prio_status still covers priority
    op.create_unique_constraint("uq_status", "orders", ["status"])
    with op.batch_alter_table("orgs") as batch_op:
        batch_op.create_unique_constraint("uq_orgs_name", ["name"])
        batch_op.drop_constraint("uq_orgs_name", type_="unique")
    op.drop_constraint("no_such_constraint", "orders", type_="check")            # unknown: nothing changes


def downgrade():
    pass
