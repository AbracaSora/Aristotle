"""Explicit multi-target materials and independent outbound purposes."""

import sqlalchemy as sa
from alembic import op

revision = "0008_material_scopes"
down_revision = "0007_material_target"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("materials", sa.Column("rag_targets", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column(
        "materials", sa.Column("processing_revision", sa.Integer(), nullable=False, server_default="0")
    )
    for purpose in ("embedding", "explanation", "practice"):
        op.add_column(
            "materials",
            sa.Column(purpose + "_allowed", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    op.execute(
        sa.text(
            "UPDATE materials SET embedding_allowed = external_processing_allowed, explanation_allowed = external_processing_allowed"
        )
    )


def downgrade():
    if not op.get_context().as_sql:
        changed = op.get_bind().scalar(
            sa.text(
                "SELECT count(*) FROM materials WHERE json_array_length(rag_targets) > 1 "
                "OR practice_allowed OR embedding_allowed <> external_processing_allowed "
                "OR explanation_allowed <> external_processing_allowed"
            )
        )
        if changed:
            raise RuntimeError("存在多范围或分用途资料，降级请恢复升级前备份")
    for purpose in ("practice", "explanation", "embedding"):
        op.drop_column("materials", purpose + "_allowed")
    op.drop_column("materials", "processing_revision")
    op.drop_column("materials", "rag_targets")
