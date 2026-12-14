"""Persist immutable learner-owned, request-idempotent portrait snapshots."""

import sqlalchemy as sa
from alembic import op

revision = "0006_learning_portrait"
down_revision = "0005_personal_papers"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "learning_portraits",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_id", sa.String(), nullable=False),
        sa.Column("generated_at", sa.Float(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.UniqueConstraint("user_id", "request_id"),
    )
    op.create_index("ix_learning_portraits_user_id", "learning_portraits", ["user_id"])


def downgrade():
    if not op.get_context().as_sql:
        if op.get_bind().scalar(sa.text("SELECT count(*) FROM learning_portraits")):
            raise RuntimeError("迁移包含学习画像快照，请从升级前备份恢复")
    op.drop_index("ix_learning_portraits_user_id", table_name="learning_portraits")
    op.drop_table("learning_portraits")
