"""Keep legacy associations intact. Only new retrieval-only imports carry a target."""

import sqlalchemy as sa
from alembic import op

revision = "0007_material_target"
down_revision = "0006_learning_portrait"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("materials", sa.Column("rag_target", sa.String(), nullable=True))


def downgrade():
    if not op.get_context().as_sql:
        if op.get_bind().scalar(sa.text("SELECT count(*) FROM materials WHERE rag_target IS NOT NULL")):
            raise RuntimeError("存在检索专用资料，降级请恢复升级前备份")
    op.drop_column("materials", "rag_target")
