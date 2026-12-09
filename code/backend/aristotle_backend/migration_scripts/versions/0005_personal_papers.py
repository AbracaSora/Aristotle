"""Track a private paper as the source of a report and allow explicit paper closure."""

import sqlalchemy as sa
from alembic import op

revision = "0005_personal_papers"
down_revision = "0004_diagnostic_selection"
branch_labels = None
depends_on = None


def paper_status(values):
    with op.batch_alter_table("final_tests") as batch:
        batch.drop_constraint("test_status", type_="check")
        batch.create_check_constraint("test_status", f"status IN ({values})")


ORIGINAL = "'generating','ready','generation_failed','submitted'"


def upgrade():
    op.create_table(
        "practice_sheets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("knowledge_id", sa.String(), sa.ForeignKey("curriculum_points.id"), nullable=False),
        sa.Column("request_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column("generation_context", sa.JSON(), nullable=False),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("submissions", sa.JSON(), nullable=False),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("started_at", sa.Float(), nullable=True),
        sa.CheckConstraint(
            "status IN ('generating','ready','completed','abandoned','generation_failed')",
            name="practice_status",
        ),
        sa.UniqueConstraint("user_id", "request_id"),
    )
    paper_status(ORIGINAL + ",'abandoned'")
    with op.batch_alter_table("content_reports") as batch:
        batch.alter_column("question_key", existing_type=sa.String(), nullable=True)
        batch.add_column(sa.Column("final_test_id", sa.String()))
        batch.add_column(sa.Column("paper_question_key", sa.String()))
        batch.add_column(sa.Column("practice_sheet_id", sa.String()))
        batch.create_check_constraint(
            "report_source",
            "(question_key IS NOT NULL AND final_test_id IS NULL AND practice_sheet_id IS NULL AND paper_question_key IS NULL) OR (question_key IS NULL AND paper_question_key IS NOT NULL AND ((final_test_id IS NOT NULL AND practice_sheet_id IS NULL) OR (final_test_id IS NULL AND practice_sheet_id IS NOT NULL)))",
        )
        batch.create_foreign_key("fk_report_practice", "practice_sheets", ["practice_sheet_id"], ["id"])
        batch.create_foreign_key("fk_report_final_test", "final_tests", ["final_test_id"], ["id"])


def downgrade():
    if not op.get_context().as_sql:
        used = op.get_bind().scalar(
            sa.text("SELECT count(*) FROM content_reports WHERE final_test_id IS NOT NULL")
        )
        closed = op.get_bind().scalar(sa.text("SELECT count(*) FROM final_tests WHERE status='abandoned'"))
        practice = op.get_bind().scalar(sa.text("SELECT count(*) FROM practice_sheets"))
        if used or closed or practice:
            raise RuntimeError("迁移包含个人试卷报告或弃卷记录，请从升级前备份恢复")
    with op.batch_alter_table("content_reports") as batch:
        batch.drop_constraint("report_source", type_="check")
        batch.drop_constraint("fk_report_practice", type_="foreignkey")
        batch.drop_column("practice_sheet_id")
        batch.drop_constraint("fk_report_final_test", type_="foreignkey")
        batch.drop_column("paper_question_key")
        batch.drop_column("final_test_id")
        batch.alter_column("question_key", existing_type=sa.String(), nullable=False)
    paper_status(ORIGINAL)
    op.drop_table("practice_sheets")
