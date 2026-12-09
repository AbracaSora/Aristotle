"""Freeze diagnostic targets and make existing published chapters selectable."""

import sqlalchemy as sa
from alembic import op
from aristotle_backend.chapter_scopes import upgrade_scope_sql

revision = "0004_diagnostic_selection"
down_revision = "0003_curriculum_tests"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("diagnostic_rounds", sa.Column("selection", sa.JSON(), nullable=True))
    for statement in upgrade_scope_sql(op.get_context().dialect.name):
        op.execute(sa.text(statement))


def downgrade():
    op.drop_column("diagnostic_rounds", "selection")
