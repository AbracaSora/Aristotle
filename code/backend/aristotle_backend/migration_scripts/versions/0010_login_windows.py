"""Keep login cooldowns across workers and audit each series under a random identifier."""

import sqlalchemy as sa
from alembic import op

revision = "0010_login_windows"
down_revision = "0009_point_access"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "login_windows",
        sa.Column("key", sa.String(), primary_key=True),
        sa.Column("trace", sa.String(), nullable=False),
        sa.Column("failures", sa.JSON(), nullable=False),
        sa.Column("blocked_until", sa.Float(), nullable=False),
        sa.Column("expires_at", sa.Float(), nullable=False),
    )
    op.create_index("ix_login_windows_expires_at", "login_windows", ["expires_at"])
    op.create_table(
        "login_events",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("trace", sa.String(), nullable=False),
        sa.Column("event", sa.String(), nullable=False),
        sa.Column("at", sa.Float(), nullable=False),
    )
    op.create_index("ix_login_events_at", "login_events", ["at"])


def downgrade():
    if not op.get_context().as_sql and op.get_bind().scalar(sa.text("SELECT count(*) FROM login_events")):
        raise RuntimeError("存在登录审计数据，请先备份并按恢复方案回退。")
    op.drop_table("login_events")
    op.drop_table("login_windows")
