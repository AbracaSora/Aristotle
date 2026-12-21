"""Persist only prior access affected by changes to published prerequisites."""

import sqlalchemy as sa
from alembic import op

revision = "0009_point_access"
down_revision = "0008_material_scopes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("preserved_access", sa.JSON(), nullable=True))


def downgrade():
    if not op.get_context().as_sql and op.get_bind().scalar(
        sa.text("SELECT count(*) FROM users WHERE preserved_access IS NOT NULL")
    ):
        raise RuntimeError("存在已保留的知识点权限，请先恢复对应的图版本和备份")
    op.drop_column("users", "preserved_access")
