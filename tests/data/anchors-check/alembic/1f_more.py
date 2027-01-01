"""more: priority, locale, a renamed column (Alembic revision; read as text by anchors-check, never imported)"""
from alembic import op
import sqlalchemy as sa

revision = "b2"
down_revision = "a1"


def upgrade():
    op.add_column("orders", sa.Column("prio", sa.Integer(), nullable=False, server_default="0"))
    op.alter_column("orders", "prio", new_column_name="priority")
    with op.batch_alter_table("orgs") as batch_op:
        batch_op.add_column(sa.Column("locale", sa.String(), nullable=True))
    op.drop_column("orders", "note")
    op.execute("ALTER TABLE orders ADD COLUMN legacy_code text NOT NULL DEFAULT ''")


def downgrade():
    op.drop_table("orders")
