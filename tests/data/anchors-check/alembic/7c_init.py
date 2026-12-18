"""initial schema (Alembic revision)"""
from alembic import op
import sqlalchemy as sa

revision = "a1"
down_revision = None


def upgrade():
    op.create_table(
        "orgs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("org_id", sa.Uuid(), sa.ForeignKey("orgs.id"), nullable=False),
        sa.Column("title", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("tmp", sa.String(), default="x"),
    )
    op.create_index("ix_orders_title", "orders", ["title"], unique=True)


def downgrade():
    op.drop_table("orders")
    op.drop_table("orgs")
